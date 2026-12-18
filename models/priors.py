"""Bridge trained predictions to the native online learner, without a daemon."""
from pathlib import Path
from models.selector import recommend
ROOT=Path(__file__).resolve().parents[1]

def native_options(role,profile,prior_path,model_dir=None):
    recommendation=recommend(role,profile,model_dir)
    if recommendation['fallback']:
        return ROOT/'vendor'/'smart'/'ttorrent',['--threads','auto','--regular','auto','--optimistic','1'],recommendation
    rows=[]
    if role=='download':
        for cell in sorted(recommendation['candidates'],key=lambda r:r['T']):
            rows.append(f'threads\t{cell["T"]}\t{cell["predicted_mib_s"]*1048576:.6f}')
        threads='auto'
    else:
        for cell in sorted(recommendation['candidates'],key=lambda r:r['K']):
            if cell['T']==recommendation['T'] and cell['O']==recommendation['O']:
                rows.append(f'regular\t{cell["K"]}\t{cell["predicted_mib_s"]*1048576:.6f}')
        threads=str(recommendation['T'])
    prior_path=Path(prior_path).resolve();prior_path.parent.mkdir(exist_ok=True,parents=True)
    prior_path.write_text('# MLP predicted byte/s; actual measurements update these estimates.\n'+'\n'.join(rows)+'\n',encoding='utf-8')
    return ROOT/'vendor'/'deep'/'ttorrent',['--threads',str(threads),'--regular','auto',
        '--optimistic',str(recommendation['O']),'--neural-priors',str(prior_path)],recommendation
