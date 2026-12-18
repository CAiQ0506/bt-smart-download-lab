"""Sequential native TCP experiments for the advisor's K/O/T questions.

Every trial records its exact argv, binary hash, raw receiver events and
integrity checks. No GUI animation timings enter any performance metric.
"""
import argparse,asyncio,csv,hashlib,json,random,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
import smart_benchmark as bt

def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()

def configuration(threads=4,regular=4,optimistic=1,policy='fixed',seed=7321):
    def select(label,t=None,k=4,upload=False):
        if label.startswith('course-'):
            count=int(label.split('-')[1])
            return ROOT/'vendor/basic/ttorrent',['--threads',str(count)]
        opts=['--threads',str(threads),'--regular',str(regular),'--optimistic',str(optimistic),
              '--thread-epoch','0.6','--choke-epoch','0.75','--stall-seconds','1.5','--seed',str(seed)]
        if policy=='epsilon':
            opts[1]='auto';opts[3]='auto'
        if policy=='single-window':opts+=['--scheduler','fifo']
        return ROOT/'vendor/smart/ttorrent',opts
    return select

async def execute(args):
    out=args.output.resolve();out.mkdir(parents=True,exist_ok=False)
    dataset,source=bt.fixture(out/'dataset')
    payload,files=dataset.verify(source)
    args.small=False;args.smart_client=None;args.phase='download'
    schedule=[]
    if args.part=='joint':
        for repeat in range(1,4):
            for scenario in ['upload','changing']:
                for t in [1,4,8]:
                    for k in [3,4,6]:
                        for o in [0,1,2]:
                            schedule.append(dict(repeat=repeat,scenario=scenario,T=t,K=k,O=o,upload=True,policy='fixed'))
    elif args.part=='download':
        for repeat in range(1,4):
            for scenario in ['uniform','heterogeneous','changing']:
                for t in [1,2,4,8,12,16]:
                    schedule.append(dict(repeat=repeat,scenario=scenario,T=t,K=4,O=1,upload=False,policy='fixed'))
    elif args.part=='course':
        for repeat in range(1,4):
            for t in [1,4,12]:
                schedule.append(dict(repeat=repeat,scenario='uniform',T=t,K=None,O=None,upload=False,policy=f'course-{t}'))
    random.Random(7321).shuffle(schedule)
    plan={'part':args.part,'repeats':3,'random_seed':7321,'schedule':schedule,
          'upload_window_s':args.upload_seconds,'cpu_unit':'sum of user and system CPU time across threads',
          'method':'native C clients; actual loopback HTTP Tracker and TCP Peers; no animation pacing',
          'files':len(files),'bytes':dataset.total,'pieces':dataset.piece_count,'info_hash':dataset.info_hash.hex(),
          'payload_sha256':hashlib.sha256(payload).hexdigest(),'files_sha256':files,
          'client_hashes':{n:sha(ROOT/'vendor'/n/'ttorrent') for n in ['basic','smart']},
          'boundary':'K/O count upload authorizations; T counts native workers; source peers grant download independently',
          'tested_grid':'finite grid, not a proof of global optimality'}
    (out/'plan.json').write_text(json.dumps(plan,ensure_ascii=False,indent=2),encoding='utf-8')
    results=[]
    for i,cell in enumerate(schedule,1):
        bt.variant=configuration(cell['T'],cell['K'],cell['O'],cell['policy'],7321)
        tag=f'{i:03d}-r{cell["repeat"]}-{cell["scenario"]}-t{cell["T"]}-k{cell["K"]}-o{cell["O"]}'
        label=cell['policy'] if cell['policy'].startswith('course-') else 'fixed'
        # Native harness needs the known legacy label to avoid smart-only flags.
        if label.startswith('course-'):
            legacy_count=cell['T']
            bt.variant=lambda *_,n=legacy_count,**kw:(ROOT/'vendor/basic/ttorrent',['--threads',str(n)])
            label='old-12'
        result=await bt.trial(dataset,payload,files,args,out,tag,label,cell['scenario'],
                              cell['repeat'],cell['T'],cell['K'],cell['upload'])
        result.update(cell);result['variant']=cell['policy'];result['workers']=str(cell['T'])
        if cell['upload']:
            amounts=[0]*12;first=[None]*12
            with (out/'trials'/tag/'wire.csv').open() as stream:
                for e in csv.DictReader(stream):
                    elapsed=float(e['seconds'])
                    if e['direction']=='upload' and 0<=elapsed<=args.upload_seconds:
                        peer=int(e['peer']);amounts[peer]+=int(e['bytes'])
                        if first[peer] is None:first[peer]=elapsed
            result.update(window_bytes=sum(amounts),window_mib_s=sum(amounts)/1048576/args.upload_seconds,
                          window_per_peer=amounts,first_payload_per_peer=first,
                          served_peers=sum(x>0 for x in amounts),
                          jain_fairness=sum(amounts)**2/(12*sum(x*x for x in amounts)) if any(amounts) else 0)
        else:result['window_mib_s']=result['goodput_mib_s']
        results.append(result)
        (out/'results.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
        print(json.dumps({'done':i,'total':len(schedule),'tag':tag,'success':result['success'],
                          'seconds':result['seconds'],'mib_s':result['window_mib_s']},ensure_ascii=False),flush=True)
    print('EXPERIMENTS_COMPLETE',flush=True)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--part',choices=['joint','download','course'],required=True)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--upload-seconds',type=float,default=6.0)
    p.add_argument('--timeout',type=float,default=95)
    p.add_argument('--work-root',type=Path,default=Path.home()/'.cache/bt-teacher-study')
    asyncio.run(execute(p.parse_args()))
if __name__=='__main__':main()
