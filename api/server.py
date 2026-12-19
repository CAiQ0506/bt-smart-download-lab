"""Local seed interface and reproducible experiment platform, stdlib only."""
import argparse,json,re,sys,tempfile
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs,urlsplit
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from api.torrents import MAX_TORRENT_BYTES,inspect_torrent
from api.jobs import JobManager,running_study
from api.demo_swarm import DemoSwarm
from models.selector import recommend

def openapi():
    paths={
        '/api/health':{'get':{'summary':'运行状态和实验资源占用情况'}},
        '/api/torrents':{'get':{'summary':'列出已上传种子'},'post':{'summary':'上传并校验原始 .torrent',
            'requestBody':{'required':True,'content':{'application/x-bittorrent':{'schema':{'type':'string','format':'binary'}}}}}},
        '/api/torrents/{id}':{'get':{'summary':'种子信息和每个文件的字节范围'}},
        '/api/demo':{'post':{'summary':'启动实际本机供数端，加载演示种子'}},
        '/api/downloads':{'get':{'summary':'下载任务列表'},'post':{'summary':'启动 course/smart/deep/speed/speed-fixed 原生客户端'}},
        '/api/downloads/{id}':{'get':{'summary':'实际切片接收和 SHA-1 分片校验进度'}},
        '/api/downloads/{id}/{action}':{'post':{'summary':'pause / resume / cancel'}},
        '/api/experiments':{'get':{'summary':'实验任务列表'},'post':{'summary':'启动 smoke/download/joint/evaluate/speed 实验'}},
        '/api/experiments/{id}':{'get':{'summary':'实验状态、实际测量结果和日志'}},
        '/api/studies':{'get':{'summary':'读取已有受控实验，不重新测速'}},
        '/api/models/recommend':{'get':{'summary':'根据已知场景返回神经网络配置或回退策略'}}}
    for path,methods in paths.items():
        for method,spec in methods.items():
            spec['responses']={'200':{'description':'成功'},'201':{'description':'任务或种子已创建'},
                               '400':{'description':'输入不合法'},'404':{'description':'资源不存在'},
                               '409':{'description':'性能实验或任务占用资源'}}
            parameters=[{'name':name,'in':'path','required':True,'schema':{'type':'string'}}
                        for name in re.findall(r'\{([^}]+)\}',path)]
            if parameters:spec['parameters']=parameters
    paths['/api/downloads']['post']['requestBody']={'required':True,'content':{'application/json':{'schema':{
        'type':'object','required':['torrent_id'],'properties':{
            'torrent_id':{'type':'string','pattern':'^[a-f0-9]{24}$'},
            'policy':{'type':'string','enum':['course','smart','deep','speed','speed-fixed'],'default':'speed'},
            'threads':{'oneOf':[{'type':'integer','minimum':1,'maximum':16},{'type':'string','enum':['auto']}]},
            'regular':{'oneOf':[{'type':'integer','minimum':0,'maximum':32},{'type':'string','enum':['auto']}]},
            'optimistic':{'type':'integer','minimum':0,'maximum':4}}}}}}
    paths['/api/downloads/{id}']['get']['responses']['200']['description']='任务状态、文件校验进度，以及速度版的speed_control实际与目标数量'
    return {'openapi':'3.0.3','info':{'title':'BT 智能下载实验平台','version':'1.1.0'},'paths':paths}

def make_handler(runtime):
    runtime=Path(runtime);seeds=runtime/'torrents';seeds.mkdir(parents=True,exist_ok=True)
    manager=JobManager(runtime)
    demo=[None]
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,format,*args):pass
        def reply(self,status,data,mime='application/json; charset=utf-8'):
            raw=data if isinstance(data,bytes) else json.dumps(data,ensure_ascii=False).encode('utf-8')
            self.send_response(status);self.send_header('Content-Type',mime)
            self.send_header('Content-Length',str(len(raw)));self.send_header('Cache-Control','no-store')
            self.send_header('X-Content-Type-Options','nosniff');self.end_headers();self.wfile.write(raw)
        def body(self,raw=False):
            size=int(self.headers.get('Content-Length','0'))
            if not 0<size<=MAX_TORRENT_BYTES:raise ValueError('请求正文大小不合法')
            value=self.rfile.read(size)
            if len(value)!=size:raise ValueError('请求正文被截断')
            if raw:return value
            data=json.loads(value)
            if not isinstance(data,dict):raise ValueError('JSON 正文必须是对象')
            return data
        def safe(self,method):
            try:method()
            except BlockingIOError as error:self.reply(409,{'error':str(error)})
            except (ValueError,TypeError,json.JSONDecodeError,UnicodeError) as error:self.reply(400,{'error':str(error)})
            except (KeyError,FileNotFoundError):self.reply(404,{'error':'资源不存在'})
            except Exception as error:self.reply(500,{'error':type(error).__name__+': '+str(error)})
        def do_GET(self):self.safe(self.get)
        def do_POST(self):self.safe(self.post)
        def get(self):
            url=urlsplit(self.path);parts=url.path.strip('/').split('/');q=parse_qs(url.query)
            if url.path in ['/','/app.js','/style.css','/compact.css']:
                filename={'/':'index.html','/app.js':'app.js','/style.css':'style.css','/compact.css':'compact.css'}[url.path]
                mime={'index.html':'text/html; charset=utf-8','app.js':'application/javascript; charset=utf-8',
                      'style.css':'text/css; charset=utf-8','compact.css':'text/css; charset=utf-8'}[filename]
                return self.reply(200,(ROOT/'web'/filename).read_bytes(),mime)
            if url.path=='/api/openapi.json':return self.reply(200,openapi())
            if url.path=='/api/health':return self.reply(200,{'status':'ok','native_client':(ROOT/'vendor/smart/ttorrent').is_file(),
                'active_study':running_study(),'busy':bool(manager.busy()),'models_ready':all((ROOT/'models'/(s+'.json')).is_file() for s in ['download','upload'])})
            if parts==['api','torrents']:return self.reply(200,[inspect_torrent(p) for p in sorted(seeds.glob('*.torrent'))])
            if len(parts)==3 and parts[:2]==['api','torrents']:
                if not re.fullmatch('[a-f0-9]{24}',parts[2]):raise ValueError('种子编号不合法')
                return self.reply(200,inspect_torrent(seeds/(parts[2]+'.torrent')))
            if parts in [['api','downloads'],['api','experiments']]:
                kind='download' if parts[-1]=='downloads' else 'experiment'
                return self.reply(200,[manager.snapshot(k) for k,v in manager.jobs.copy().items() if v['kind']==kind])
            if len(parts)==3 and parts[:2] in [['api','downloads'],['api','experiments']]:return self.reply(200,manager.snapshot(parts[2]))
            if url.path=='/api/models/recommend':return self.reply(200,recommend(q.get('role',['download'])[0],q.get('profile',['uniform'])[0]))
            if url.path=='/api/studies':
                output={}
                for label,home in [('prior',ROOT/'results'/'prior-study'),('new',ROOT/'experiments'/'data')]:
                    output[label]={}
                    if home.is_dir():
                        for folder in home.iterdir():
                            path=folder/'results.json'
                            if path.is_file():
                                try:output[label][folder.name]=json.loads(path.read_text(encoding='utf-8'))
                                except json.JSONDecodeError:pass
                return self.reply(200,output)
            self.reply(404,{'error':'接口不存在'})
        def post(self):
            parts=urlsplit(self.path).path.strip('/').split('/')
            if parts==['api','demo']:
                if manager.busy():raise BlockingIOError('性能实验正在运行，完成后可加载演示种子')
                if demo[0] is None:demo[0]=DemoSwarm(runtime/'demo')
                import shutil
                meta=inspect_torrent(demo[0].torrent);shutil.copy2(demo[0].torrent,seeds/(meta['id']+'.torrent'))
                return self.reply(201,meta)
            if parts==['api','torrents']:
                raw=self.body(True)
                with tempfile.NamedTemporaryFile(dir=seeds,suffix='.upload',delete=False) as stream:
                    temporary=Path(stream.name);stream.write(raw)
                try:
                    meta=inspect_torrent(temporary);dest=seeds/(meta['id']+'.torrent')
                    temporary.replace(dest)
                finally:
                    if temporary.exists():temporary.unlink()
                return self.reply(201,meta)
            if parts==['api','downloads']:
                data=self.body();identifier=data.get('torrent_id','')
                if not re.fullmatch('[a-f0-9]{24}',identifier):raise ValueError('种子编号不合法')
                path=seeds/(identifier+'.torrent');meta=inspect_torrent(path)
                return self.reply(201,manager.download(meta,path,data))
            if parts==['api','experiments']:return self.reply(201,manager.experiment(self.body()))
            if len(parts)==4 and parts[:2]==['api','downloads']:
                return self.reply(200,manager.control(parts[2],parts[3]))
            self.reply(404,{'error':'接口不存在'})
    Handler.manager=manager
    return Handler

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--host',default='127.0.0.1');parser.add_argument('--port',type=int,default=8870)
    parser.add_argument('--runtime',type=Path,default=ROOT/'runtime');args=parser.parse_args()
    server=ThreadingHTTPServer((args.host,args.port),make_handler(args.runtime))
    print(f'BT experiment platform: http://{args.host}:{args.port}',flush=True)
    server.serve_forever()
if __name__=='__main__':main()
