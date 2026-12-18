"""Run MLP warm-start plus measured ε-greedy updates in the native client."""
import argparse,json,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from models.priors import native_options

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('torrent',type=Path)
    p.add_argument('--profile',choices=['uniform','heterogeneous','changing'],default='uniform')
    p.add_argument('--role',choices=['download','upload'],default='download')
    p.add_argument('--output',type=Path,default=ROOT/'runtime'/'deep-download')
    p.add_argument('--seed-seconds',type=float,default=0);a=p.parse_args()
    a.output.mkdir(parents=True,exist_ok=True)
    client,options,decision=native_options(a.role,a.profile,a.output/'neural-priors.tsv')
    (a.output/'decision.json').write_text(json.dumps(decision,ensure_ascii=False,indent=2),encoding='utf-8')
    if a.seed_seconds:options+=['--seed-seconds',str(a.seed_seconds)]
    print(json.dumps({k:v for k,v in decision.items() if k!='candidates'},ensure_ascii=False),flush=True)
    raise SystemExit(subprocess.run([str(client),*options,str(a.torrent.resolve())],cwd=a.output).returncode)
if __name__=='__main__':main()
