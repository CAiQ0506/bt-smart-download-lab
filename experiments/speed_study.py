"""Predeclared speed-first native TCP experiments, frozen earlier clients as controls."""
import argparse,asyncio,hashlib,json,random,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'tools'))
import speed_benchmark as bt
from models.priors import native_options

def schedule(part):
    cells=[]
    if part in ('main','pilot'):
        profiles=['lan','latency','few-highrtt','changing','reciprocal'] if part=='main' else ['few-highrtt','reciprocal']
        variants=['course-12','balanced','deep-balanced','speed-conservative','speed-max','speed-auto'] if part=='main' else ['balanced','speed-max','speed-auto']
        for repeat in range(1,4 if part=='main' else 2):
            for profile in profiles:
                for variant in variants:cells.append(dict(repeat=repeat,scenario=profile,variant=variant))
    elif part=='sensitivity':
        for repeat in range(1,4):
            for profile in ['lan','few-highrtt']:
                for t in [1,2,4,8,12,16]:
                    cells.append(dict(repeat=repeat,scenario=profile,variant='thread-scan',T=t))
            for slices in [16,32,64,128,256,512]:
                cells.append(dict(repeat=repeat,scenario='few-highrtt',variant='slice-scan',S=slices))
    elif part=='ablation':
        for repeat in range(1,4):
            for variant in ['speed-max','one-block-per-peer','small-window']:
                cells.append(dict(repeat=repeat,scenario='few-highrtt',variant=variant))
            for profile in ['rare-leave','reciprocal']:
                for variant in ['sequential','rarest','speed-auto']:
                    cells.append(dict(repeat=repeat,scenario=profile,variant=variant))
    random.Random(261218).shuffle(cells)
    return cells

def options(cell,root,number):
    variant=cell['variant'];profile=cell['scenario']
    common=['--thread-epoch','0.8','--choke-epoch','0.75','--stall-seconds','1.5','--seed','261218']
    if variant=='course-12':return ROOT/'vendor/basic/ttorrent',['--threads','12']
    if variant=='balanced':return ROOT/'vendor/smart/ttorrent',['--threads','auto','--regular','auto','--optimistic','1',*common]
    if variant=='deep-balanced':
        client,args,_=native_options('download','changing' if profile=='changing' else 'uniform',root/f'priors-{number:03d}.tsv')
        return client,[*args,*common]
    client=ROOT/'vendor/speed/ttorrent'
    if variant=='speed-auto':return client,['--threads','auto','--regular','auto','--optimistic','1',*common]
    config={'T':16,'P':24,'B':48,'S':512,'K':16,'J':8,'piece':'auto','slice':'sequential'}
    if variant=='speed-conservative':config.update(T=4,P=4,B=8,S=32,K=4)
    if variant=='thread-scan':config.update(T=cell['T'])
    if variant=='slice-scan':config.update(T=8,P=12,B=32,S=cell['S'])
    if variant=='one-block-per-peer':config['J']=1
    if variant=='small-window':config['S']=32
    if variant in ['sequential','rarest']:config['piece']=variant
    args=['--tuning','off','--threads',str(config['T']),'--regular',str(config['K']),'--optimistic','1',
          '--download-peers',str(config['P']),'--blocks',str(config['B']),'--slices',str(config['S']),
          '--per-peer-blocks',str(config['J']),'--piece-strategy',config['piece'],'--slice-strategy',config['slice']]
    return client,[*args,*common]

async def execute(args):
    root=args.output.resolve();root.mkdir(parents=True,exist_ok=False)
    args.small=args.part=='pilot' and not args.large_pilot;args.smart_client=None;args.phase='speed';args.peer_count=16
    dataset,source=bt.fixture(root/'dataset',args.small);payload,files=dataset.verify(source)
    cells=schedule(args.part)
    if args.variants:cells=[c for c in cells if c['variant'] in args.variants]
    if args.scenarios:cells=[c for c in cells if c['scenario'] in args.scenarios]
    if not cells:raise ValueError('Selected schedule is empty')
    plan={'part':args.part,'objective':'maximize complete verified download goodput; no resource plateau tolerance',
          'seed':261218,'schedule':cells,'files':len(files),'bytes':dataset.total,'pieces':dataset.piece_count,
          'files_sha256':files,'info_hash':dataset.info_hash.hex(),'payload_sha256':hashlib.sha256(payload).hexdigest(),
          'method':'native C clients and real TCP, software-controlled overlapping RTT and paced links',
          'source_peers':4 if args.small else 16,'shared_pacing_mib_s':8,
          'profiles':{'lan':'3ms overlapping RTT; 1.4MiB/s per source',
                      'latency':'80ms overlapping RTT; 1.4MiB/s per source',
                      'few-highrtt':'200ms overlapping RTT; only four of sixteen advertised sources unchoke the downloader',
                      'changing':'45ms RTT; 2/.2MiB/s halves exchange at second 4',
                      'reciprocal':'partial bitmaps; 1s bootstrap; actual valid upload plus local unchoke enables reciprocal download',
                      'rare-leave':'only peer0 holds 4 rare pieces; it leaves after second 2'},
          'K_definition':'before=baseline ordinary grant count, optimized=current ordinary grant count; O is separate',
          'timing':'native process start through exit; model startup inference is excluded and separately disclosed',
          'stall_rule':'terminate after 15 seconds without a newly verified piece; failures are not successful timings',
          'deep_baseline':'earlier frozen model, no retraining on this RTT/pacing workload',
          'binaries':{n:hashlib.sha256((ROOT/'vendor'/n/'ttorrent').read_bytes()).hexdigest()
                      for n in ['basic','smart','deep','speed']}}
    (root/'plan.json').write_text(json.dumps(plan,ensure_ascii=False,indent=2),encoding='utf-8')
    results=[]
    for i,cell in enumerate(cells,1):
        client,argv=options(cell,root,i)
        bt.variant=lambda *_,c=client,a=argv,**kw:(c,list(a))
        label='old-12' if cell['variant']=='course-12' else 'fixed'
        tag=f'{i:03d}-r{cell["repeat"]}-{cell["scenario"]}-{cell["variant"]}'
        if 'T' in cell:tag+=f'-t{cell["T"]}'
        if 'S' in cell:tag+=f'-s{cell["S"]}'
        row=await bt.trial(dataset,payload,files,args,root,tag,label,cell['scenario'],cell['repeat'])
        row.update(cell);row['command_options']=argv
        results.append(row)
        (root/'results.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
        print(json.dumps({'done':i,'total':len(cells),'part':args.part,'scenario':cell['scenario'],
                          'variant':cell['variant'],'success':row['success'],'seconds':row['seconds'],
                          'mib_s':row['goodput_mib_s'],'files':row['matched_files'],'decisions':row['controller_decisions']},ensure_ascii=False),flush=True)
    print('SPEED_STUDY_COMPLETE',flush=True)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--part',choices=['pilot','main','sensitivity','ablation'],required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--timeout',type=float,default=70)
    parser.add_argument('--upload-seconds',type=float,default=6)
    parser.add_argument('--large-pilot',action='store_true')
    parser.add_argument('--variants',nargs='+')
    parser.add_argument('--scenarios',nargs='+')
    parser.add_argument('--work-root',type=Path,default=Path.home()/'.cache/bt-speed-study')
    asyncio.run(execute(parser.parse_args()))
if __name__=='__main__':main()
