"""Summarize every cell, preserving failed runs and the candidate grid."""
import argparse,hashlib,json,statistics
from collections import defaultdict
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def cells(records,keys,metric):
    groups=defaultdict(list)
    for r in records:groups[tuple(r.get(k) for k in keys)].append(r)
    output=[]
    for key,rr in sorted(groups.items(),key=lambda x:str(x[0])):
        good=[r for r in rr if r['success'] and r.get(metric) is not None]
        values=[r[metric] for r in good]
        row={**dict(zip(keys,key)),'runs':len(rr),'successes':sum(r['success'] for r in rr),
             'median':statistics.median(values) if values else None,
             'minimum':min(values) if values else None,'maximum':max(values) if values else None,
             'raw':values,'metric':metric,'trial_tags':[r['tag'] for r in rr]}
        for field in ['cpu_seconds','peak_rss_mib','served_peers','jain_fairness']:
            v=[r[field] for r in good if field in r and r[field] is not None]
            if v:row[field]=statistics.median(v)
        output.append(row)
    return output

def best(candidates,efficiency=.98):
    eligible=[r for r in candidates if r['successes']==r['runs'] and r['median'] is not None]
    if not eligible:return None
    peak=max(eligible,key=lambda r:r['median'])
    near=[r for r in eligible if r['median']>=peak['median']*efficiency]
    recommendation=min(near,key=lambda r:(r.get('T',0),r.get('K',0)+r.get('O',0),r.get('K',0),r.get('O',0)))
    return {'fastest':peak,'resource_recommendation':recommendation,'efficiency_threshold':efficiency}

def summarize(data):
    joint=json.loads((data/'joint'/'results.json').read_text(encoding='utf-8'))
    out={'joint':cells(joint,['scenario','T','K','O'],'window_mib_s')}
    out['slot_recommendations']={scenario:best([r for r in out['joint'] if r['scenario']==scenario])
                                 for scenario in ['upload','changing']}
    out['slots_at_each_T']={scenario:{str(t):best([r for r in out['joint'] if r['scenario']==scenario and r['T']==t])
                        for t in [1,4,8]} for scenario in ['upload','changing']}
    out['parts']={}
    for part in ['joint','download','course','model-evaluation']:
        path=data/part/'results.json'
        if not path.is_file():continue
        rr=json.loads(path.read_text(encoding='utf-8'))
        out['parts'][part]={'runs':len(rr),'successes':sum(r['success'] for r in rr),
                            'failed_tags':[r['tag'] for r in rr if not r['success']],
                            'sha256':hashlib.sha256(path.read_bytes()).hexdigest()}
        if part=='download':
            out['download']=cells(rr,['scenario','T'],'goodput_mib_s')
            out['download_seconds']=cells(rr,['scenario','T'],'seconds')
            out['thread_recommendations']={s:best([r for r in out['download'] if r['scenario']==s])
                                          for s in ['uniform','heterogeneous','changing']}
        elif part=='course':out['course']=cells(rr,['T'],'seconds')
        elif part=='model-evaluation':
            out['evaluation']=cells(rr,['role','scenario','policy'],'window_mib_s')
            out['evaluation_seconds']=cells(rr,['role','scenario','policy'],'seconds')
    return out

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--data',type=Path,default=ROOT/'experiments'/'data')
    p.add_argument('--output',type=Path,default=ROOT/'results'/'advisor-summary.json');a=p.parse_args()
    out=summarize(a.data);a.output.parent.mkdir(exist_ok=True,parents=True)
    a.output.write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
    compact={}
    for scenario,result in out['slot_recommendations'].items():
        compact[scenario]={name:{field:cell[field] for field in ['T','K','O','median']}
                           for name,cell in result.items() if isinstance(cell,dict)}
    print(json.dumps({'parts':out['parts'],'slots':compact}))
if __name__=='__main__':main()
