"""Run validated native clients and whitelisted experiment commands, no shell."""
import csv,json,os,re,signal,subprocess,sys,threading,time,uuid
from pathlib import Path
from models.selector import recommend
from models.priors import native_options
ROOT=Path(__file__).resolve().parents[1]

def running_study():
    registration=ROOT/'results'/'speed-preregistration.json'
    if registration.is_file():
        plan=json.loads(registration.read_text(encoding='utf-8'));done=0
        for part in plan['parts']:
            path=ROOT/'experiments'/'data'/('speed-'+part)/'results.json'
            try:done+=len(json.loads(path.read_text(encoding='utf-8'))) if path.exists() else 0
            except json.JSONDecodeError:return {'part':'speed-study','state':'writing','total':plan['total']}
        if done<plan['total']:return {'part':'speed-study','done':done,'total':plan['total']}
    for part in ['joint','download','course','model-evaluation','speed-main','speed-sensitivity','speed-ablation','speed-grants']:
        root=ROOT/'experiments'/'data'/part
        if (root/'plan.json').is_file():
            plan=json.loads((root/'plan.json').read_text(encoding='utf-8'))
            path=root/'results.json'
            try:done=len(json.loads(path.read_text(encoding='utf-8'))) if path.exists() else 0
            except json.JSONDecodeError:return {'part':part,'state':'writing'}
            if done<len(plan['schedule']):return {'part':part,'done':done,'total':len(plan['schedule'])}
    return None

def bounded(value,minimum,maximum,name,allow_auto=False):
    if allow_auto and value=='auto':return value
    if type(value) is not int or not minimum<=value<=maximum:raise ValueError(f'{name} 超出范围')
    return value

class JobManager:
    def __init__(self,runtime):
        self.runtime=Path(runtime);self.runtime.mkdir(exist_ok=True,parents=True)
        self.jobs={};self.lock=threading.Lock()

    def busy(self):
        return running_study() or any(j['status'] in ['running','paused','queued'] for j in self.jobs.copy().values())

    def _create(self,kind):
        with self.lock:
            if self.busy():raise BlockingIOError('已有下载或性能实验正在运行，请等待完成')
            identifier=uuid.uuid4().hex[:16];home=self.runtime/'jobs'/identifier;home.mkdir(parents=True)
            job={'id':identifier,'kind':kind,'status':'queued','created':time.time(),
                 'verified_pieces':set(),'received':{},'log':[],'home':home}
            self.jobs[identifier]=job;return job

    def _run(self,job,command,cwd,callback=None):
        job['status']='running';job['started']=time.time();job['command']=command
        try:
            proc=subprocess.Popen(command,cwd=cwd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                                  text=True,errors='replace',env={**os.environ,'TTORRENT_PROGRESS':'1'},
                                  start_new_session=True)
            job['process']=proc
            with (job['home']/'client.log').open('w',encoding='utf-8') as stream:
                for line in proc.stdout:
                    if line.startswith(('BT_','SMART_','SPEED_','policy ','Error','error','Cannot','COMPLETED','{')):
                        stream.write(line);stream.flush()
                        job['log']=(job['log']+[line.rstrip()])[-16:]
                    if line.startswith('BT_VERIFIED '):job['verified_pieces'].add(int(line.split()[1]))
                    elif line.startswith('BT_RECEIVED '):
                        parts=line.split()
                        if len(parts)>=4:
                            try:piece,offset,length=map(int,parts[1:4]);job['received'][(piece,offset)]=length
                            except ValueError:pass
                    elif line.startswith('SMART_STATE '):
                        v=line.split();job['telemetry']={'T':int(v[2]),'K':int(v[3]),'O':int(v[4]),'download_bytes_s':float(v[5])}
                    elif line.startswith('SPEED_STATE '):job['speed_control']=json.loads(line.split(' ',1)[1])
            code=proc.wait();job['returncode']=code
            if job['status']!='cancelled':job['status']='completed' if code==0 else 'failed'
            if callback:callback(job)
        except Exception as error:job['status']='failed';job['error']=str(error)
        finally:
            job['ended']=time.time()
            (job['home']/'result.json').write_text(json.dumps(self.snapshot(job['id']),ensure_ascii=False,indent=2),encoding='utf-8')

    def download(self,metadata,torrent_path,options):
        if os.name!='posix':raise ValueError('请在 WSL Ubuntu 中启动实验平台以运行原生客户端')
        policy=options.get('policy','speed')
        if policy not in ['course','smart','deep','speed','speed-fixed']:raise ValueError('未知下载策略')
        threads=bounded(options.get('threads','auto'),1,16,'线程数',True)
        regular=bounded(options.get('regular','auto'),0,32,'普通槽',True)
        optimistic=bounded(options.get('optimistic',1),0,4,'乐观槽')
        decision=None
        if metadata['total_bytes']==0 or metadata['total_bytes']>=2**31:raise ValueError('当前课程客户端支持总大小小于 2 GiB 的非空任务')
        if not metadata['native_http_tracker_supported']:raise ValueError('当前客户端需要种子提供 HTTP Tracker')
        job=self._create('download');job['torrent']=metadata
        import shutil
        shutil.copy2(torrent_path,job['home']/'input.torrent')
        if policy=='course' and threads=='auto':threads=1
        client=ROOT/'vendor'/('basic' if policy=='course' else 'speed' if policy in ['speed','speed-fixed'] else 'smart')/'ttorrent'
        if policy=='speed-fixed':
            threads=16;regular=16;optimistic=1
            argv=[str(client),'--tuning','off','--threads','16','--regular','16','--optimistic','1',
                  '--download-peers','24','--blocks','48','--slices','512','--per-peer-blocks','8',
                  '--piece-strategy','auto','--slice-strategy','sequential','--thread-epoch','0.8','--choke-epoch','0.75']
        elif policy=='deep':
            client,args,decision=native_options('download',options.get('profile','uniform'),job['home']/'neural-priors.tsv')
            threads='auto';regular='auto';optimistic=decision['O'];argv=[str(client),*args]
        else:
            argv=[str(client),'--threads',str(threads)]
            if policy!='course':argv+=['--regular',str(regular),'--optimistic',str(optimistic)]
            if policy=='speed':argv+=['--thread-epoch','0.8','--choke-epoch','0.75']
        argv+=['input.torrent']
        job['configuration']={'policy':policy,'T':threads,'K':regular,'O':optimistic};job['decision']=decision
        threading.Thread(target=self._run,args=(job,argv,job['home']),daemon=True).start()
        return self.snapshot(job['id'])

    def experiment(self,options):
        kind=options.get('kind','smoke')
        if kind not in ['smoke','download','joint','evaluate','speed']:raise ValueError('未知实验类型')
        if os.name!='posix':raise ValueError('请在 WSL Ubuntu 中运行协议实验')
        job=self._create('experiment');job['experiment_kind']=kind
        output=job['home']/'measurements';job['measurement_path']=output
        if kind=='smoke':
            argv=[sys.executable,str(ROOT/'tools'/'smart_benchmark.py'),'--phase','smoke',
                  '--variants','fixed','intelligent','--repeats','1','--output',str(output)]
        elif kind=='speed':
            argv=[sys.executable,str(ROOT/'experiments'/'speed_study.py'),'--part','pilot','--output',str(output)]
        elif kind=='evaluate':
            argv=[sys.executable,str(ROOT/'experiments'/'evaluate_models.py'),'--output',str(output)]
        else:argv=[sys.executable,str(ROOT/'experiments'/'teacher_study.py'),'--part',kind,'--output',str(output)]
        threading.Thread(target=self._run,args=(job,argv,ROOT),daemon=True).start()
        return self.snapshot(job['id'])

    def control(self,identifier,action):
        job=self.jobs[identifier];proc=job.get('process')
        if job['kind']!='download':raise ValueError('实验任务不支持暂停，以保留测量条件')
        if proc is None or proc.poll() is not None:raise ValueError('任务已结束')
        if action=='pause' and job['status']=='running':os.killpg(proc.pid,signal.SIGSTOP);job['status']='paused'
        elif action=='resume' and job['status']=='paused':os.killpg(proc.pid,signal.SIGCONT);job['status']='running'
        elif action=='cancel':
            if job['status']=='paused':os.killpg(proc.pid,signal.SIGCONT)
            job['status']='cancelled';os.killpg(proc.pid,signal.SIGTERM)
        else:raise ValueError('当前状态不支持该操作')
        return self.snapshot(identifier)

    def snapshot(self,identifier):
        job=self.jobs[identifier].copy()
        out={k:v for k,v in job.items() if k not in ['home','process','verified_pieces','received','torrent','measurement_path']}
        out['elapsed_s']=round(job.get('ended',time.time())-job.get('started',job['created']),3)
        if 'torrent' in job:
            meta=job['torrent'];verified=set(job['verified_pieces']);out['verified_pieces']=len(verified)
            out['piece_count']=meta['piece_count'];out['name']=meta['name'];out['files']=[]
            for file in meta['files']:
                start=file['offset'];end=start+file['bytes'];done=0
                for p in range(start//meta['piece_bytes'],(end-1)//meta['piece_bytes']+1) if end>start else []:
                    if p in verified:done+=max(0,min(end,(p+1)*meta['piece_bytes'])-max(start,p*meta['piece_bytes']))
                out['files'].append({**file,'verified_bytes':done})
            out['verified_piece_indices']=sorted(verified)
            out['received_slices']=[[p,o,n] for (p,o),n in job['received'].copy().items()]
            out['piece_bytes']=meta['piece_bytes']
        if 'measurement_path' in job:
            path=job['measurement_path']/'results.json'
            try:out['results']=json.loads(path.read_text(encoding='utf-8')) if path.exists() else []
            except json.JSONDecodeError:out['results']=[]
        return out
