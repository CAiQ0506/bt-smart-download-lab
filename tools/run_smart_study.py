"""Run performance phases sequentially, never competing with another trial."""
import argparse,json,subprocess,sys
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True)
p.add_argument('--torrent',type=Path,required=True);p.add_argument('--source',type=Path,required=True)
a=p.parse_args();root=a.output.resolve();root.mkdir(parents=True,exist_ok=False)
base=[sys.executable,str(Path(__file__).with_name('smart_benchmark.py'))]
phases=[
('download',['--phase','download','--variants','old-12','previous','fixed','intelligent','no-priority','--timeout','22']),
('old-four',['--phase','download','--variants','old-4','--scenarios','uniform','--timeout','35']),
('sync-ablation',['--phase','download','--variants','all-sync','--scenarios','heterogeneous','--timeout','22']),
('explore-ablation',['--phase','download','--variants','no-explore','--scenarios','changing','--timeout','22']),
('threads',['--phase','threads','--timeout','22']),
('unchoke',['--phase','unchoke','--upload-seconds','7.5','--timeout','18']),
('public',['--phase','public','--torrent',str(a.torrent),'--source',str(a.source),
           '--variants','old-12','fixed','intelligent','--timeout','90'])]
for name,flags in phases:
    command=base+['--output',str(root/name),'--repeats','3']+flags
    print('START '+name,flush=True)
    with (root/(name+'.log')).open('wb') as log:subprocess.run(command,stdout=log,stderr=subprocess.STDOUT,check=True)
    rows=json.loads((root/name/'results.json').read_text())
    print(json.dumps({'phase':name,'runs':len(rows),'successes':sum(r['success'] for r in rows),
                      'timeouts':sum(r['timed_out'] for r in rows)}),flush=True)
print('STUDY COMPLETE',flush=True)
