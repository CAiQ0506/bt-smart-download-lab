"""Measure deployed stdlib inference separately from native transfer timing."""
import json,platform,statistics,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from models.selector import recommend
out={}
for role in ['download','upload']:
    values=[]
    for _ in range(120):
        start=time.perf_counter();recommend(role,'uniform');values.append((time.perf_counter()-start)*1000)
    out[role]={'repeats':len(values),'median_ms':statistics.median(values),'minimum_ms':min(values),
               'maximum_ms':max(values),'p95_ms':sorted(values)[113],
               'platform':platform.platform(),'python':platform.python_version(),
               'method':'includes model JSON loading, portable inference and candidate enumeration; outside native transfer timing'}
path=ROOT/'results'/'inference-performance.json';path.write_text(json.dumps(out,indent=2),encoding='utf-8')
validation=ROOT/'results'/'validation.json'
if validation.exists():
    data=json.loads(validation.read_text(encoding='utf-8'));data['inference_performance']=out
    validation.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(out))
