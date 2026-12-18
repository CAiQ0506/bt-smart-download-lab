#!/usr/bin/python3
"""QA shim: interrupt, audit durable pieces, optionally tamper, then resume.
Run through smart_benchmark --smart-client; this is not a performance client.
"""
import hashlib,os,signal,subprocess,sys
from pathlib import Path
from torrent_dataset import Dataset
client=Path(__file__).resolve().parents[1]/'vendor/smart/ttorrent'
dataset=Dataset(Path(sys.argv[-1]))
command=[str(client),*sys.argv[1:]]
print('SMART_RECOVERY_BINARY '+hashlib.sha256(client.read_bytes()).hexdigest(),flush=True)
def execute(interrupt=False,protected=frozenset()):
    child=subprocess.Popen(command,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    interrupted=False;verified=0
    for line in child.stdout:
        sys.stdout.buffer.write(line);sys.stdout.buffer.flush()
        if line.startswith(b'BT_RECEIVED ') and int(line.split()[1]) in protected:
            child.terminate();child.wait();raise AssertionError('Durable piece was downloaded again')
        if line.startswith(b'BT_VERIFIED '):
            verified+=1
            if interrupt and not interrupted and verified>=3:
                child.send_signal(signal.SIGINT);interrupted=True
    return child.wait(),interrupted
rc,stopped=execute(True)
assert stopped and rc==130,(rc,stopped)
root=Path.cwd()/dataset.name if b'files' in dataset.info else Path.cwd()
bits=(root/f'{dataset.piece_count*20}_bitmap').read_bytes()
saved={i for i in range(dataset.piece_count) if bits[i//8]&(128>>(i%8))}
assert saved and len(saved)<dataset.piece_count
payload=b''.join(dataset.file_path(Path.cwd(),row).read_bytes() for row in dataset.rows)
for piece in saved:
    begin=piece*dataset.piece_bytes
    assert hashlib.sha1(payload[begin:begin+dataset.piece_bytes]).digest()==dataset.hashes[piece*20:piece*20+20]
print(f'SMART_RECOVERY_CHECKPOINT {len(saved)}',flush=True)
if os.getenv('SMART_TEST_TAMPER')=='1':
    piece=min(saved);absolute=piece*dataset.piece_bytes;position=0
    for row in dataset.rows:
        if position<=absolute<position+row['bytes']:
            with dataset.file_path(Path.cwd(),row).open('r+b') as stream:
                stream.seek(absolute-position);value=stream.read(1)
                stream.seek(absolute-position);stream.write(bytes([value[0]^1]))
            break
        position+=row['bytes']
    saved.remove(piece);print(f'SMART_RECOVERY_TAMPER {piece}',flush=True)
rc,_=execute(False,saved)
assert rc==0,rc
print('SMART_RECOVERY_PASS durable pieces retained; corrupt claim rehashed',flush=True)
