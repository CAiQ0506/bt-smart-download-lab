"""Independent ordinary-slot and slice-order controls on a fresh 16 MiB fixture."""
import argparse,asyncio,hashlib,json,random,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
import speed_benchmark as bt
from torrent_dataset import Dataset,encode

def fixture(parent):
    parent.mkdir(parents=True,exist_ok=False);home=parent/'grant-lab';home.mkdir()
    total=16*1048576+113;payload=random.Random(261219).randbytes(total);offset=0;files=[]
    for i in range(32):
        length=total//32+(i%7-3)*131 if i<31 else total-offset
        name=f'file-{i:03d}.bin';(home/name).write_bytes(payload[offset:offset+length]);offset+=length
        files.append({b'length':length,b'path':[name.encode()]})
    piece=262144
    info={b'name':b'grant-lab',b'files':files,b'piece length':piece,
          b'pieces':b''.join(hashlib.sha1(payload[i:i+piece]).digest() for i in range(0,total,piece))}
    path=parent/'fixture.torrent';path.write_bytes(encode({b'announce':b'http://127.0.0.1/announce',b'info':info}))
    return Dataset(path),parent

async def execute(args):
    root=args.output.resolve();root.mkdir(parents=True,exist_ok=False)
    dataset,source=fixture(root/'dataset');payload,files=dataset.verify(source)
    args.small=False;args.smart_client=None;args.phase='speed';args.peer_count=16
    cells=[]
    for repeat in range(1,4):
        for k in [0,1,2,4,6,8,12,16]:cells.append({'repeat':repeat,'factor':'K','value':k,'scenario':'reciprocal'})
        for value in ['sequential','interleave']:cells.append({'repeat':repeat,'factor':'slice','value':value,'scenario':'few-highrtt'})
    random.Random(261219).shuffle(cells)
    plan={'part':'speed-grants','schedule':cells,'total':len(cells),'repeats':3,'seed':261219,
          'purpose':'isolate ordinary grant count from all other knobs, and compare slice order with the same pipeline',
          'files':len(files),'bytes':dataset.total,'pieces':dataset.piece_count,'files_sha256':files,
          'fixed':'T8 P16 B32 S256 O1; regular K only changes in the reciprocal sweep',
          'scope':'fresh 32-file workload; do not merge its absolute times with the 128-file primary comparison',
          'binary_sha256':hashlib.sha256((ROOT/'vendor/speed/ttorrent').read_bytes()).hexdigest(),
          'source_sha256':{str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest()
                           for p in [Path(__file__),ROOT/'tools/pipelined_network.py',ROOT/'tools/speed_benchmark.py']}}
    (root/'plan.json').write_text(json.dumps(plan,ensure_ascii=False,indent=2),encoding='utf-8')
    results=[]
    for i,cell in enumerate(cells,1):
        k=cell['value'] if cell['factor']=='K' else 8
        order=cell['value'] if cell['factor']=='slice' else 'sequential'
        argv=['--tuning','off','--threads','8','--regular',str(k),'--optimistic','1',
              '--download-peers','16','--blocks','32','--slices','256','--piece-strategy','auto',
              '--slice-strategy',order,'--choke-epoch','0.75','--thread-epoch','0.8',
              '--stall-seconds','1.5','--seed','261219']
        bt.variant=lambda *_,a=argv,**kw:(ROOT/'vendor/speed/ttorrent',list(a))
        tag=f'{i:03d}-r{cell["repeat"]}-{cell["factor"]}-{cell["value"]}'
        row=await bt.trial(dataset,payload,files,args,root,tag,'fixed',cell['scenario'],cell['repeat'])
        row.update(cell);results.append(row)
        (root/'results.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
        print(json.dumps({'done':i,'total':len(cells),'part':'grants','factor':cell['factor'],'value':cell['value'],
                          'success':row['success'],'seconds':row['seconds'],'mib_s':row['goodput_mib_s']}),flush=True)
    print('SPEED_GRANTS_COMPLETE',flush=True)

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--timeout',type=float,default=70);parser.add_argument('--upload-seconds',type=float,default=6)
    parser.add_argument('--work-root',type=Path,default=Path.home()/'.cache/bt-speed-study')
    asyncio.run(execute(parser.parse_args()))
if __name__=='__main__':main()
