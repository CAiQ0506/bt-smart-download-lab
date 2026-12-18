"""Freeze all 171 scheduled speed-first trials, then run them sequentially."""
import argparse,hashlib,json,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from experiments.speed_study import schedule

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-base',type=Path,default=ROOT/'experiments'/'data')
    args=parser.parse_args()
    parts=['main','sensitivity','ablation']
    files=[*list((ROOT/'vendor'/'speed').glob('*.c')),*list((ROOT/'vendor'/'speed').glob('*.h')),
           ROOT/'vendor'/'speed'/'smart_engine.inc',ROOT/'tools'/'speed_benchmark.py',
           ROOT/'tools'/'pipelined_network.py',ROOT/'experiments'/'speed_study.py']
    hashes={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
    plan={'objective':'highest verified complete-download goodput, no 95/98-percent resource tolerance',
          'parts':{part:schedule(part) for part in parts},'total':sum(len(schedule(p)) for p in parts),
          'source_sha256':hashes,'repeats':3,'random_order_seed':261218,
          'exclusions':'development pilot trials excluded; every scheduled formal trial retained, including failures'}
    target=(ROOT/'results'/'speed-preregistration.json') if args.output_base.resolve()==(ROOT/'experiments'/'data').resolve() else args.output_base/'speed-registration.json'
    target.parent.mkdir(parents=True,exist_ok=True)
    if any((args.output_base/('speed-'+part)).exists() for part in parts):
        raise FileExistsError('Keep existing raw trials; choose a fresh --output-base directory')
    if target.exists():raise FileExistsError('Pre-registration exists; keep the previous experiment immutable')
    target.write_text(json.dumps(plan,ensure_ascii=False,indent=2),encoding='utf-8')
    for part in parts:
        assert all(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==sha for p,sha in hashes.items())
        subprocess.run([sys.executable,'-u',str(ROOT/'experiments'/'speed_study.py'),'--part',part,
                        '--output',str(args.output_base/('speed-'+part))],cwd=ROOT,check=True)
    print('ALL_SPEED_EXPERIMENTS_COMPLETE',flush=True)
if __name__=='__main__':main()
