"""Fresh native-client trials after fitting; never evaluate on training runs."""
import argparse,asyncio,csv,hashlib,json,random,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'tools'))
import smart_benchmark as bt
from models.selector import recommend
from models.priors import native_options

async def execute(args):
    root=args.output.resolve();root.mkdir(parents=True,exist_ok=False)
    dataset,source=bt.fixture(root/'dataset');payload,files=dataset.verify(source)
    args.small=False;args.smart_client=None;args.phase='download'
    schedule=[]
    for role,profiles in [('download',['uniform','heterogeneous','changing']),('upload',['upload','changing'])]:
        for scenario in profiles:
            for repeat in range(1,4):
                for policy in ['fixed-4+1','epsilon','deep-fixed','deep-hybrid']:
                    schedule.append(dict(role=role,scenario=scenario,repeat=repeat,policy=policy))
    if args.smoke:schedule=[dict(role='download',scenario='uniform',repeat=1,policy='deep-hybrid')]
    random.Random(99173).shuffle(schedule)
    plan={'stage':'independent post-training native TCP evaluation','schedule':schedule,'seed':99173,
          'upload_window_s':args.upload_seconds,'files':len(files),'bytes':dataset.total,'pieces':dataset.piece_count,
          'info_hash':dataset.info_hash.hex(),'files_sha256':files,
          'binaries':{n:hashlib.sha256((ROOT/'vendor'/n/'ttorrent').read_bytes()).hexdigest() for n in ['smart','deep']},
          'models':{n:hashlib.sha256((ROOT/'models'/(n+'.json')).read_bytes()).hexdigest() for n in ['download','upload']}}
    (root/'plan.json').write_text(json.dumps(plan,ensure_ascii=False,indent=2),encoding='utf-8')
    results=[]
    for i,cell in enumerate(schedule,1):
        evidence=root/'trials'/f'{i:03d}-{cell["role"]}-{cell["scenario"]}-{cell["policy"]}-r{cell["repeat"]}'
        profile='uniform' if cell['scenario']=='upload' else cell['scenario']
        decision=recommend(cell['role'],profile)
        if decision['fallback']:raise ValueError('Models must be trained before evaluation')
        if cell['policy']=='deep-hybrid':
            client,options,decision=native_options(cell['role'],profile,evidence/'neural-priors.tsv')
        else:
            client=ROOT/'vendor'/'smart'/'ttorrent'
            if cell['policy']=='deep-fixed':t,k,o=decision['T'],decision['K'],decision['O']
            elif cell['policy']=='epsilon':t,k,o='auto','auto',1
            else:t,k,o=4,4,1
            options=['--threads',str(t),'--regular',str(k),'--optimistic',str(o)]
        options+=['--thread-epoch','0.6','--choke-epoch','0.75','--stall-seconds','1.5','--seed','99173']
        bt.variant=lambda *_,c=client,opts=options,**kw:(c,list(opts))
        # The harness creates evidence itself; native_options creates only its parent.
        # Relocate the prior file above the per-trial folder to keep mkdir exclusive.
        if evidence.exists():
            prior=evidence/'neural-priors.tsv';dest=root/(evidence.name+'-priors.tsv');prior.replace(dest);evidence.rmdir()
            options[options.index('--neural-priors')+1]=str(dest)
        row=await bt.trial(dataset,payload,files,args,root,evidence.name,'fixed',cell['scenario'],
                           cell['repeat'],None,4,cell['role']=='upload')
        row.update(cell);row['variant']=cell['policy'];row['model_decision']={k:v for k,v in decision.items() if k!='candidates'}
        row['workers']=options[options.index('--threads')+1]
        row['regular']=options[options.index('--regular')+1]
        row['optimistic']=int(options[options.index('--optimistic')+1])
        if cell['role']=='upload':
            amount=0
            with (evidence/'wire.csv').open() as stream:
                for e in csv.DictReader(stream):
                    if e['direction']=='upload' and 0<=float(e['seconds'])<=args.upload_seconds:amount+=int(e['bytes'])
            row['window_mib_s']=amount/1048576/args.upload_seconds
        else:row['window_mib_s']=row['goodput_mib_s']
        log=(evidence/'client.log').read_text(encoding='utf-8',errors='replace')
        row['native_priors_loaded']='SMART_NEURAL_PRIOR' in log
        if cell['policy']=='deep-hybrid' and not row['native_priors_loaded']:raise AssertionError('Native client did not consume model priors')
        results.append(row);(root/'results.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
        print(json.dumps({'done':i,'total':len(schedule),'role':cell['role'],'policy':cell['policy'],
                          'success':row['success'],'seconds':row['seconds'],'mib_s':row['window_mib_s']}),flush=True)
    print('MODEL_EVALUATION_COMPLETE',flush=True)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--smoke',action='store_true');p.add_argument('--upload-seconds',type=float,default=6.0)
    p.add_argument('--timeout',type=float,default=35)
    p.add_argument('--work-root',type=Path,default=Path.home()/'.cache/bt-teacher-evaluation')
    asyncio.run(execute(p.parse_args()))
if __name__=='__main__':main()
