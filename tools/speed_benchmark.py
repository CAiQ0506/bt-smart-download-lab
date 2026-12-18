"""Real TCP BitTorrent experiments; no synthetic performance results.

The deterministic 80-file fixture isolates scheduling effects. --phase public
uses the independently verified 397-file public torrent, preserving its info.
"""
import argparse, asyncio, csv, hashlib, json, os, platform, random, re, resource
import shutil, socket, statistics, struct, tempfile, time
from contextlib import AsyncExitStack
from pathlib import Path
from urllib.parse import unquote_to_bytes, urlsplit
from torrent_dataset import Dataset, encode
from pipelined_network import EgressBudget,PipelinedSource

ROOT=Path(__file__).resolve().parents[1]
BLOCK=16384
def packet(kind,body=b''):return struct.pack('!IB',len(body)+1,kind)+body
async def message(reader):
    size,=struct.unpack('!I',await reader.readexactly(4))
    if size>1024*1024:raise ValueError('Oversize peer message')
    return await reader.readexactly(size) if size else b''

def fixture(parent,small=False):
    parent.mkdir(parents=True,exist_ok=True)
    total=(2 if small else 64)*1048576+113
    count=4 if small else 128
    payload=random.Random(1326).randbytes(total)
    chunk=total//count;offset=0;files=[]
    home=parent/'smart-lab';home.mkdir(exist_ok=True)
    for i in range(count):
        length=chunk+(i%7-3)*131 if i<count-1 else total-offset
        name=f'file-{i:03d}.bin'
        (home/name).write_bytes(payload[offset:offset+length]);offset+=length
        files.append({b'length':length,b'path':[name.encode()]})
    piece=65536 if small else 262144
    info={b'name':b'smart-lab',b'files':files,b'piece length':piece,
          b'pieces':b''.join(hashlib.sha1(payload[i:i+piece]).digest() for i in range(0,total,piece))}
    torrent=parent/'fixture.torrent';torrent.write_bytes(encode({b'announce':b'http://127.0.0.1/announce',b'info':info}))
    return Dataset(torrent),parent

def variant(label,threads=None,regular=4,upload=False):
    if label=='old-4':return ROOT/'vendor/basic/ttorrent',['--threads','4']
    if label=='old-12':return ROOT/'vendor/basic/ttorrent',['--threads','12']
    if label=='old-epsilon':return ROOT/'vendor/strategy/ttorrent',[]
    args=['--threads',str(threads or ('auto' if label in ('intelligent','no-priority','no-explore') else 4)),
          '--regular',str(regular),'--optimistic','1','--thread-epoch','0.6','--choke-epoch','0.75',
          '--stall-seconds','1.5','--seed','1326']
    if label=='fifo':args+=['--scheduler','fifo','--no-priority']
    if label=='previous':args+=['--scheduler','previous','--no-priority']
    if label=='all-sync':args+=['--checkpoint-all']
    if label=='no-priority':args+=['--no-priority']
    if label=='no-explore':args+=['--no-exploration']
    return ROOT/'vendor/smart/ttorrent',args

async def trial(dataset,payload,files,args,root,tag,label,scenario,repeat,threads=None,regular=4,upload=False):
    evidence=root/'trials'/tag;evidence.mkdir(parents=True,exist_ok=False)
    work_root=args.work_root.resolve();work_root.mkdir(parents=True,exist_ok=True)
    temporary=tempfile.TemporaryDirectory(prefix='run-',dir=work_root);home=Path(temporary.name)
    assert home.resolve().parent==work_root
    peer_count=getattr(args,"peer_count",16) if not args.small else 4
    if args.phase=='public':peer_count=16
    opened=set();tasks=set();errors=[];ports=[]
    seen=set();verified=set();commits={};thread_ids=set();last_verified=[0.0];stalled=[False]
    received=[0]*peer_count;wire=duplicates=bad_requests=0
    starts=stops=peak_threads=peak_rss=0;states=[];grants=[];speed_states=[];speed_decisions=[];network_next=0.0
    active=0;peak_active=0;first_payload=None
    priority=dataset.rows[-1]
    cursor=sum(row['bytes'] for row in dataset.rows[:-1])
    target_pieces=set(range(cursor//dataset.piece_bytes,(dataset.total-1)//dataset.piece_bytes+1))
    target_time=None
    start=None
    budget=EgressBudget(8)
    header=b'\x13BitTorrent protocol'+bytes(8)+dataset.info_hash
    rare=set(range(dataset.piece_count*2//3,min(dataset.piece_count,dataset.piece_count*2//3+4)))
    stream=(evidence/'wire.csv').open('w',newline='');trace=csv.writer(stream)
    trace.writerow(['seconds','peer','piece','offset','bytes','direction'])
    def elapsed():return time.monotonic()-start
    def latency(peer):
        if args.small:return .003
        if args.phase=='public':return .001
        if scenario=='heterogeneous':return .080 if peer<peer_count//2 else .012
        if scenario=='changing':
            return (.010 if peer<peer_count//2 else .065) if elapsed()<2 else (.065 if peer<peer_count//2 else .010)
        return .025
    async def seed(reader,writer,index):
        nonlocal wire,duplicates,bad_requests,active,peak_active
        opened.add(writer)
        def request(piece,offset,size):
            nonlocal active,peak_active
            active+=1;peak_active=max(peak_active,active)
        def response(piece,offset,size):
            nonlocal wire,active,duplicates
            key=(piece,offset,size)
            if key in seen:duplicates+=size
            seen.add(key);active-=1;wire+=size
            trace.writerow([round(elapsed(),6),index,piece,offset,size,'download'])
        def upload(piece,offset,size):
            received[index]+=size
            trace.writerow([round(elapsed(),6),index,piece,offset,size,'upload'])
        def invalid():
            nonlocal bad_requests
            bad_requests+=1
        try:
            source=PipelinedSource(dataset,payload,index,peer_count,scenario,elapsed,budget,request,response,upload,invalid)
            await source.run(reader,writer)
        except (asyncio.IncompleteReadError,ConnectionError,BrokenPipeError):pass
        except Exception as error:errors.append(repr(error))
        finally:
            if 'source' in locals():errors.extend(source.errors)
            opened.discard(writer);writer.close()

    async def leecher(reader,writer,index):
        opened.add(writer)
        try:
            # Bound buffering so receiver capacity affects actual socket progress.
            sock=writer.get_extra_info('socket');sock.setsockopt(socket.SOL_SOCKET,socket.SO_RCVBUF,16384)
            hello=await reader.readexactly(68)
            if hello[:48]!=header:raise ValueError('upload handshake info_hash mismatch')
            writer.write(header+f'-UL0001-{index:012d}'.encode()+packet(5,bytes((dataset.piece_count+7)//8))+packet(2))
            await writer.drain();allowed=False;sequence=index*13;pending={}
            async def request_one():
                nonlocal sequence
                piece=(sequence//(dataset.piece_bytes//BLOCK))%dataset.piece_count
                offset=(sequence%(dataset.piece_bytes//BLOCK))*BLOCK
                sequence+=1
                length=min(BLOCK,dataset.total-piece*dataset.piece_bytes-offset)
                if length<=0:return
                key=(piece,offset);pending[key]=length
                writer.write(packet(6,struct.pack('!III',piece,offset,length)))
                await writer.drain()
            while True:
                body=await message(reader)
                if not body:continue
                if body[0]==1:
                    allowed=True;pending.clear()
                    for _ in range(2):await request_one()
                elif body[0]==0:allowed=False;pending.clear()
                elif body[0]==7:
                    piece,offset=struct.unpack('!II',body[1:9]);data=body[9:]
                    begin=piece*dataset.piece_bytes+offset
                    if data!=payload[begin:begin+len(data)]:raise ValueError('Bad uploaded content')
                    pending.pop((piece,offset),None);received[index]+=len(data)
                    trace.writerow([round(elapsed(),6),index,piece,offset,len(data),'upload'])
                    capacity=([.20,.30,.45,.70,1.0,1.3,1.6,1.8,2.0,2.3,2.5,2.8][index])*1048576
                    if scenario=='changing' and elapsed()>args.upload_seconds/2:capacity=2.0*1048576 if index<4 else .25*1048576
                    await asyncio.sleep(len(data)/capacity)
                    if allowed and len(pending)<2:await request_one()
        except (asyncio.IncompleteReadError,ConnectionError,BrokenPipeError):pass
        except Exception as error:errors.append(repr(error))
        finally:opened.discard(writer);writer.close()

    async def tracker(reader,writer):
        try:
            request=await reader.readuntil(b'\r\n\r\n')
            query=dict(item.split('=',1) for item in urlsplit(request.split(b' ',2)[1].decode()).query.split('&'))
            if unquote_to_bytes(query['info_hash'])!=dataset.info_hash:raise ValueError('tracker info_hash mismatch')
            compact=b''.join(socket.inet_aton('127.0.0.1')+struct.pack('!H',port) for port in ports)
            body=encode({b'interval':1800,b'peers':compact})
            writer.write(b'HTTP/1.0 200 OK\r\nContent-Length: '+str(len(body)).encode()+b'\r\n\r\n'+body);await writer.drain()
        except Exception as error:errors.append(repr(error))
        finally:writer.close()

    process=None;sampler=None
    try:
        async with AsyncExitStack() as stack:
            for index in range(peer_count):
                async def handler(reader,writer,i=index):
                    task=asyncio.current_task();tasks.add(task)
                    try:await (leecher if upload else seed)(reader,writer,i)
                    finally:tasks.discard(task)
                server=await asyncio.start_server(handler,'127.0.0.1',0)
                await stack.enter_async_context(server);ports.append(server.sockets[0].getsockname()[1])
            announce=await asyncio.start_server(tracker,'127.0.0.1',0);await stack.enter_async_context(announce)
            torrent=home/'trial.torrent';torrent.write_bytes(dataset.local_torrent(f'http://127.0.0.1:{announce.sockets[0].getsockname()[1]}/announce'))
            priorities=home/'priority.tsv';priorities.write_text('7\t'+priority['path']+'\n')
            if upload:
                offset=0
                for row in dataset.rows:
                    path=dataset.file_path(home,row);path.parent.mkdir(parents=True,exist_ok=True)
                    path.write_bytes(payload[offset:offset+row['bytes']]);offset+=row['bytes']
                field=bytearray((dataset.piece_count+7)//8)
                for piece in range(dataset.piece_count):field[piece//8]|=128>>(piece%8)
                bitmap_home=home/dataset.name if b'files' in dataset.info else home
                (bitmap_home/f'{dataset.piece_count*20}_bitmap').write_bytes(field)
            client,options=variant(label,threads,regular,upload)
            if 'smart' in client.parts and args.smart_client:client=args.smart_client.resolve()
            if label not in ('old-4','old-12','old-epsilon'):
                options+=['--priority-file',str(priorities)]
                if upload:options+=['--seed-seconds',str(args.upload_seconds),'--upload-limit',str(4*1048576)]
            command=[str(client),*options,'trial.torrent']
            (evidence/'command.json').write_text(json.dumps(command,ensure_ascii=False))
            before=resource.getrusage(resource.RUSAGE_CHILDREN);start=time.monotonic()
            process=await asyncio.create_subprocess_exec(*command,cwd=home,
                env={**os.environ,'TTORRENT_PROGRESS':'1','TTORRENT_POLICY_SEED':'1326'},
                stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.STDOUT)
            async def sample():
                nonlocal peak_threads,peak_rss
                while process.returncode is None:
                    try:
                        status=Path(f'/proc/{process.pid}/status').read_text()
                        n=re.search(r'^Threads:\s+(\d+)',status,re.M);rss=re.search(r'^VmHWM:\s+(\d+)',status,re.M)
                        if n:peak_threads=max(peak_threads,int(n[1]))
                        if rss:peak_rss=max(peak_rss,int(rss[1]))
                    except FileNotFoundError:pass
                    if elapsed()-last_verified[0]>15 and process.returncode is None and len(verified)<dataset.piece_count:
                        stalled[0]=True;process.terminate();return
                    await asyncio.sleep(.02)
            async def collect():
                nonlocal starts,stops,target_time,first_payload
                with (evidence/'client.log').open('wb') as log:
                    async for line in process.stdout:
                        if args.smart_client or line.startswith((b'BT_VERIFIED ',b'BT_RECEIVED ',b'BT_REJECTED ',b'SMART_',b'SPEED_',b'policy ')):
                            log.write(line)
                        if line.startswith(b'BT_VERIFIED '):
                            piece=int(line.split()[1]);verified.add(piece);commits[piece]=elapsed();last_verified[0]=elapsed()
                            if target_time is None and target_pieces<=verified:target_time=elapsed()
                        elif line.startswith(b'BT_RECEIVED ') and first_payload is None:first_payload=elapsed()
                        elif line.startswith(b'SMART_WORKER_START '):starts+=1;thread_ids.add(int(line.split()[2]))
                        elif line.startswith(b'SMART_WORKER_STOP '):stops+=1
                        elif line.startswith(b'BT_WORKER '):thread_ids.add(int(line.split()[2]))
                        elif line.startswith(b'SMART_STATE '):states.append(line.decode().split()[1:])
                        elif line.startswith(b'SMART_GRANTS '):grants.append(line.decode().split()[1:])
                        elif line.startswith(b'SPEED_STATE '):speed_states.append(json.loads(line.split(b' ',1)[1]))
                        elif line.startswith(b'SPEED_DECISION '):speed_decisions.append(json.loads(line.split(b' ',1)[1]))
                    return await process.wait()
            sampler=asyncio.create_task(sample());timed_out=False
            try:rc=await asyncio.wait_for(collect(),args.timeout)
            except asyncio.TimeoutError:
                timed_out=True;process.terminate()
                try:await asyncio.wait_for(process.wait(),10)
                except asyncio.TimeoutError:process.kill();await process.wait()
                rc=process.returncode
            seconds=elapsed();after=resource.getrusage(resource.RUSAGE_CHILDREN)
            cpu=after.ru_utime+after.ru_stime-before.ru_utime-before.ru_stime
            matches=0
            if rc==0 and not upload:
                for row,expected in zip(dataset.rows,files,strict=True):
                    path=dataset.file_path(home,row)
                    if path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest()==expected['sha256']:matches+=1
            success=(rc==0 and not timed_out and not errors and not bad_requests and (upload or matches==len(files)))
            actual_workers=12 if label=='old-12' else 1 if label=='old-epsilon' else threads or ('auto' if label in ('intelligent','no-priority','no-explore') else 4)
            outcome=dict(tag=tag,variant=label,scenario=scenario,repeat=repeat,workers=str(actual_workers),
                regular=str(regular),seconds=round(seconds,6),success=success,returncode=rc,timed_out=timed_out,stalled=stalled[0],
                total_bytes=dataset.total,file_count=len(files),matched_files=matches,verified_pieces=len(verified),
                goodput_mib_s=round(dataset.total/1048576/seconds,6) if success and not upload else None,
                target_file=priority['path'],target_s=round(target_time,6) if target_time is not None else None,
                cpu_seconds=round(cpu,6),peak_rss_mib=round(peak_rss/1024,3),peak_native_threads=peak_threads,
                worker_starts=starts,worker_stops=stops,distinct_thread_ids=len(thread_ids),peak_parallel_service=peak_active,
                duplicate_wire_bytes=duplicates,wire_bytes=wire,unavailable_requests=bad_requests,
                upload_bytes=sum(received),upload_mib_s=round(sum(received)/1048576/args.upload_seconds,6) if upload else None,
                upload_per_peer=received,errors=errors,controller_decisions=len(speed_decisions),
                max_active_blocks=max((s['blocks_active'] for s in speed_states),default=None),
                max_pending_slices=max((s['slices_pending'] for s in speed_states),default=None))
            (evidence/'result.json').write_text(json.dumps(outcome,indent=2,ensure_ascii=False))
            for name,items in [('states',states),('grants',grants),('controller',speed_states),('decisions',speed_decisions)]:
                (evidence/f'{name}.json').write_text(json.dumps(items))
            return outcome
    finally:
        if process and process.returncode is None:process.kill();await process.wait()
        if sampler:sampler.cancel();await asyncio.gather(sampler,return_exceptions=True)
        for writer in list(opened):writer.close()
        if tasks:
            for task in list(tasks):task.cancel()
            await asyncio.gather(*list(tasks),return_exceptions=True)
        stream.close()
        assert home.resolve().parent==work_root and home.name.startswith('run-')
        temporary.cleanup()

async def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--phase',choices=['smoke','download','threads','unchoke','public'],default='smoke')
    parser.add_argument('--repeats',type=int,default=3)
    parser.add_argument('--timeout',type=float,default=45)
    parser.add_argument('--upload-seconds',type=float,default=7.5)
    parser.add_argument('--work-root',type=Path,default=Path.home()/'.cache/ttorrent-smart')
    parser.add_argument('--torrent',type=Path);parser.add_argument('--source',type=Path)
    parser.add_argument('--variants',nargs='+')
    parser.add_argument('--smart-client',type=Path)
    parser.add_argument('--scenarios',nargs='+')
    args=parser.parse_args();args.small=args.phase=='smoke'
    root=args.output.resolve();root.mkdir(parents=True,exist_ok=False)
    if args.phase=='public':dataset=Dataset(args.torrent);source=args.source
    else:dataset,source=fixture(root/'dataset',args.small)
    payload,files=dataset.verify(source)
    manifest=dict(phase=args.phase,files=len(files),bytes=dataset.total,pieces=dataset.piece_count,
        info_hash=dataset.info_hash.hex(),payload_sha256=hashlib.sha256(payload).hexdigest(),repeats=args.repeats,
        seed=1326,gui_pacing=False,download_work_root=str(args.work_root),platform=platform.platform(),
        client_hashes={name:hashlib.sha256((ROOT/f'vendor/{name}/ttorrent').read_bytes()).hexdigest() for name in ['basic','strategy','smart']},
        method='actual TCP peers + native C clients; source content SHA1 and output SHA256 verified',files_sha256=files)
    if args.smart_client:manifest['client_hashes']['smart']=hashlib.sha256(args.smart_client.read_bytes()).hexdigest()
    (root/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2))
    schedule=[]
    if args.phase=='threads':
        for repeat in range(1,args.repeats+1):
            for n in [1,2,4,8,12,16]:schedule.append(('fixed','heterogeneous',repeat,n,4,False))
    elif args.phase=='unchoke':
        for repeat in range(1,args.repeats+1):
            for policy in ['fifo','fixed']:
                for k in [1,2,4,6,8]:schedule.append((policy,'upload',repeat,4,k,True))
            schedule.append(('fixed','upload',repeat,4,'auto',True))
    else:
        labels=args.variants or (['old-4','old-12','old-epsilon','fixed','intelligent'] if not args.small else ['old-4','fixed','intelligent'])
        scenarios=args.scenarios or (['uniform'] if args.small or args.phase=='public' else ['uniform','heterogeneous','changing','rare-leave'])
        for repeat in range(1,args.repeats+1):
            for scenario in scenarios:
                for label in labels:schedule.append((label,scenario,repeat,None,4,False))
    random.Random(1326).shuffle(schedule);rows=[]
    for index,(label,scenario,repeat,threads,regular,upload) in enumerate(schedule,1):
        tag=f'{index:03d}-r{repeat}-{scenario}-{label}-t{threads}-k{regular}'
        result=await trial(dataset,payload,files,args,root,tag,label,scenario,repeat,threads,regular,upload)
        rows.append(result)
        (root/'results.json').write_text(json.dumps(rows,indent=2,ensure_ascii=False))
        with (root/'results.csv').open('w',newline='',encoding='utf-8') as stream:
            writer=csv.DictWriter(stream,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
        print(json.dumps(result,ensure_ascii=False),flush=True)
    print(f'COMPLETED {len(rows)} actual protocol trials',flush=True)
if __name__=='__main__':asyncio.run(main())
