"""Controlled TCP source: overlapping RTT, per-link pacing and shared egress budget.

This is a software network experiment, not a public Internet speed test.
The reciprocal profile advertises partial bitmaps and verifies actual uploads.
"""
import asyncio
import struct
import time

BLOCK=16384

def packet(kind,body=b''):
    return struct.pack('!IB',len(body)+1,kind)+body

async def message(reader):
    size,=struct.unpack('!I',await reader.readexactly(4))
    if size>1048576:raise ValueError('Oversize peer message')
    return await reader.readexactly(size) if size else b''

class EgressBudget:
    def __init__(self,mib_s=8):
        self.rate=mib_s*1048576;self.next=0.0
    async def send_time(self,size):
        now=time.monotonic();self.next=max(now,self.next)+size/self.rate
        await asyncio.sleep(max(0,self.next-now))

class PipelinedSource:
    def __init__(self,dataset,payload,index,count,profile,elapsed,budget,on_request,on_response,on_upload,on_bad):
        self.dataset=dataset;self.payload=payload;self.index=index;self.count=count
        self.profile=profile;self.elapsed=elapsed;self.budget=budget
        self.on_request=on_request;self.on_response=on_response;self.on_upload=on_upload;self.on_bad=on_bad
        self.available=set(range(dataset.piece_count));self.tasks=set();self.errors=[];self.client_has=set();self.asked=set()
        self.client_grant=False;self.allowed=False;self.credit=0;self.rr=0
        if profile=='reciprocal':self.available={p for p in self.available if (p+index)%4!=0}
        if profile=='rare-leave' and index!=0:
            self.available-=set(range(dataset.piece_count*2//3,dataset.piece_count*2//3+4))

    def rtt(self):
        return .003 if self.profile=='lan' else .200 if self.profile=='few-highrtt' else .080 if self.profile=='latency' else .045

    def capacity(self):
        if self.profile=='changing':
            fast=self.index<self.count//2
            if self.elapsed()>4:fast=not fast
            return (2.0 if fast else .20)*1048576
        return (1.4 if self.profile!='rare-leave' or self.index else .8)*1048576

    async def ask(self,writer):
        if not self.client_grant:return
        for piece in sorted(self.client_has-self.available):
            key=(piece,0)
            if key in self.asked:continue
            size=min(BLOCK,self.dataset.total-piece*self.dataset.piece_bytes)
            if size>0:
                self.asked.add(key);writer.write(packet(6,struct.pack('!III',piece,0,size)))
                await writer.drain();return

    async def update_grant(self,writer):
        allowed=self.profile!='reciprocal' or self.elapsed()<1.0 or (self.client_grant and self.credit>0)
        if self.profile=='few-highrtt' and self.index>=4:allowed=False
        if allowed!=self.allowed:
            self.allowed=allowed;writer.write(packet(1 if allowed else 0));await writer.drain()

    async def run(self,reader,writer):
        ds=self.dataset;header=b'\x13BitTorrent protocol'+bytes(8)+ds.info_hash
        hello=await reader.readexactly(68)
        if hello[:48]!=header:raise ValueError('info_hash mismatch')
        field=bytearray((ds.piece_count+7)//8)
        for piece in self.available:field[piece//8]|=128>>(piece%8)
        writer.write(header+f'-SP0001-{self.index:012d}'.encode()+packet(5,bytes(field)))
        if self.profile=='reciprocal':writer.write(packet(2))
        await writer.drain()
        sending=asyncio.Lock()
        def finished(task):
            self.tasks.discard(task)
            if not task.cancelled():
                error=task.exception()
                if error and not isinstance(error,(ConnectionError,BrokenPipeError)):
                    self.errors.append(repr(error))
        async def reply(piece,offset,size):
            await asyncio.sleep(self.rtt())
            async with sending:
                await asyncio.sleep(size/self.capacity())
                await self.budget.send_time(size)
                if self.profile=='rare-leave' and self.index==0 and self.elapsed()>2.0:
                    writer.close();return
                begin=piece*ds.piece_bytes+offset
                writer.write(packet(7,struct.pack('!II',piece,offset)+self.payload[begin:begin+size]))
                await writer.drain();self.on_response(piece,offset,size)
        async def grants():
            while True:
                await self.update_grant(writer);await asyncio.sleep(.05)
        timer=asyncio.create_task(grants())
        try:
            while True:
                body=await message(reader)
                if not body:continue
                kind=body[0]
                if kind==2:await self.update_grant(writer)
                elif kind in (0,1):
                    self.client_grant=kind==1
                    await self.ask(writer);await self.update_grant(writer)
                elif kind==4 and len(body)==5:
                    piece=struct.unpack('!I',body[1:])[0];self.client_has.add(piece)
                    if self.profile=='reciprocal' and piece not in self.available:
                        writer.write(packet(2));await writer.drain()
                    await self.ask(writer)
                elif kind==7 and self.profile=='reciprocal':
                    piece,offset=struct.unpack('!II',body[1:9]);content=body[9:]
                    begin=piece*ds.piece_bytes+offset
                    if (piece,offset) not in self.asked or content!=self.payload[begin:begin+len(content)]:
                        raise ValueError('Invalid reciprocal upload')
                    self.credit+=len(content);self.on_upload(piece,offset,len(content))
                    await self.update_grant(writer);await self.ask(writer)
                elif kind==6:
                    piece,offset,size=struct.unpack('!III',body[1:])
                    length=min(ds.piece_bytes,ds.total-piece*ds.piece_bytes)
                    if piece not in self.available or not 0<size<=BLOCK or offset+size>length:
                        self.on_bad();continue
                    # Previously accepted requests may complete after a choke, as on a TCP connection.
                    self.on_request(piece,offset,size)
                    task=asyncio.create_task(reply(piece,offset,size));self.tasks.add(task)
                    task.add_done_callback(finished)
        finally:
            timer.cancel()
            for task in list(self.tasks):task.cancel()
            await asyncio.gather(timer,*list(self.tasks),return_exceptions=True)
