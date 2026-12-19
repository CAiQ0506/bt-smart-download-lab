"""A real loopback Tracker and four TCP source peers for interface demos."""
import asyncio,hashlib,random,socket,struct,sys,threading
from pathlib import Path
from urllib.parse import unquote_to_bytes,urlsplit
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tools'))
from torrent_dataset import Dataset,encode
def packet(kind,body=b''):return struct.pack('!IB',len(body)+1,kind)+body
async def message(reader):
    size,=struct.unpack('!I',await reader.readexactly(4))
    if size>1048576:raise ValueError('Peer message exceeds the supported size')
    return await reader.readexactly(size) if size else b''

class DemoSwarm:
    def __init__(self,home):
        self.home=Path(home);self.home.mkdir(parents=True,exist_ok=True)
        # A small four-file fixture keeps every file visible in the download view.
        lengths=[524288,524288,524288,262144+113]
        content=random.Random(2741).randbytes(sum(lengths))
        files=[];offset=0;source=self.home/'demo-source';source.mkdir(exist_ok=True)
        for i,length in enumerate(lengths):
            name=f'demo-{i+1:02d}.bin'
            (source/name).write_bytes(content[offset:offset+length]);offset+=length
            files.append({b'length':length,b'path':[name.encode()]})
        piece=262144;info={b'name':b'demo-source',b'files':files,b'piece length':piece,
              b'pieces':b''.join(hashlib.sha1(content[i:i+piece]).digest() for i in range(0,len(content),piece))}
        self.torrent=self.home/'demo.torrent';self.torrent.write_bytes(encode({b'announce':b'http://127.0.0.1/announce',b'info':info}))
        self.dataset=Dataset(self.torrent);self.payload,_=self.dataset.verify(self.home)
        self.loop=asyncio.new_event_loop();self.ready=threading.Event();self.servers=[];self.writers=set();self.error=None
        self.thread=threading.Thread(target=self._thread,daemon=True);self.thread.start()
        if not self.ready.wait(10):raise RuntimeError('演示供数端启动超时')
        if self.error:raise RuntimeError(self.error)
    def _thread(self):
        asyncio.set_event_loop(self.loop)
        try:self.loop.run_until_complete(self.start());self.ready.set();self.loop.run_forever()
        except Exception as error:self.error=str(error);self.ready.set()
    async def start(self):
        self.ports=[]
        for index in range(4):
            async def handler(reader,writer,i=index):await self.seed(reader,writer,i)
            server=await asyncio.start_server(handler,'127.0.0.1',0);self.servers.append(server)
            self.ports.append(server.sockets[0].getsockname()[1])
        tracker=await asyncio.start_server(self.tracker,'127.0.0.1',0);self.servers.append(tracker)
        self.torrent.write_bytes(self.dataset.local_torrent(f'http://127.0.0.1:{tracker.sockets[0].getsockname()[1]}/announce'))
    async def tracker(self,reader,writer):
        self.writers.add(writer)
        try:
            request=await reader.readuntil(b'\r\n\r\n');query=urlsplit(request.split(b' ',2)[1].decode()).query
            params=dict(v.split('=',1) for v in query.split('&'))
            if unquote_to_bytes(params['info_hash'])!=self.dataset.info_hash:raise ValueError('info_hash mismatch')
            compact=b''.join(socket.inet_aton('127.0.0.1')+struct.pack('!H',p) for p in self.ports)
            body=encode({b'interval':1800,b'peers':compact})
            writer.write(b'HTTP/1.0 200 OK\r\nContent-Length: '+str(len(body)).encode()+b'\r\n\r\n'+body);await writer.drain()
        finally:self.writers.discard(writer);writer.close()
    async def seed(self,reader,writer,index):
        self.writers.add(writer)
        try:
            hello=await reader.readexactly(68);header=b'\x13BitTorrent protocol'+bytes(8)+self.dataset.info_hash
            if hello[:48]!=header:return
            field=bytearray((self.dataset.piece_count+7)//8)
            for p in range(self.dataset.piece_count):field[p//8]|=128>>(p%8)
            writer.write(header+f'-DM0001-{index:012d}'.encode()+packet(5,bytes(field)));await writer.drain()
            while True:
                body=await message(reader)
                if body and body[0]==2:writer.write(packet(1));await writer.drain()
                elif body and body[0]==6:
                    piece,offset,size=struct.unpack('!III',body[1:]);start=piece*self.dataset.piece_bytes+offset
                    if not 0<size<=16384 or offset+size>min(self.dataset.piece_bytes,self.dataset.total-piece*self.dataset.piece_bytes):return
                    # Demonstration pacing only; formal benchmark sources are separate.
                    await asyncio.sleep(.32)
                    writer.write(packet(7,struct.pack('!II',piece,offset)+self.payload[start:start+size]));await writer.drain()
        except (asyncio.IncompleteReadError,ConnectionError,BrokenPipeError):pass
        finally:self.writers.discard(writer);writer.close()
