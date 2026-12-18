"""Two-hidden-layer MLP ensemble, exported as portable JSON weights.

This is supervised throughput prediction, not a DQN or a claim of a globally
optimal controller. Profiles are explicit experiment metadata, not oracle
knowledge inferred from future measurements.
"""
import json,math
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
PROFILES=('uniform','heterogeneous','changing')
THREADS=(1,2,4,8,12,16)
UPLOAD_THREADS=(1,4,8)
REGULAR=(3,4,6)
OPTIMISTIC=(0,1,2)

def features(t,k,o,profile):
    if profile=='upload':profile='uniform'
    if profile not in PROFILES:raise ValueError('Unknown network profile')
    return [math.log2(t)/4,k/8,o/2,*[float(profile==p) for p in PROFILES]]

def predict(model,x):
    normalized=[(v-m)/s for v,m,s in zip(x,model['input_mean'],model['input_scale'],strict=True)]
    outputs=[]
    for member in model['members']:
        value=normalized
        for i,layer in enumerate(member['layers']):
            value=[sum(v*w for v,w in zip(value,column,strict=True))+bias
                   for column,bias in zip(zip(*layer['weight']),layer['bias'],strict=True)]
            if i<len(member['layers'])-1:value=[max(0,v) for v in value]
        outputs.append(max(0,value[0]*model['output_scale']+model['output_mean']))
    mean=sum(outputs)/len(outputs)
    return mean,(sum((v-mean)**2 for v in outputs)/len(outputs))**.5

def recommend(role,profile,model_dir=None,threads=None,efficiency=.98):
    if role not in ('download','upload'):raise ValueError('role must be download or upload')
    if profile=='upload':profile='uniform'
    if profile not in PROFILES or (role=='upload' and profile=='heterogeneous'):
        return {'policy':'epsilon','fallback':True,'reason':'网络场景超出训练范围',
                'T':'auto','K':'auto','O':1}
    path=Path(model_dir or ROOT/'models')/(role+'.json')
    if not path.is_file():
        return {'policy':'epsilon','fallback':True,'reason':'模型尚未训练',
                'T':'auto','K':'auto','O':1}
    model=json.loads(path.read_text(encoding='utf-8'))
    candidates=[]
    for t in (THREADS if role=='download' else UPLOAD_THREADS):
        if threads is not None and t!=threads:continue
        for k in ((4,) if role=='download' else REGULAR):
            for o in ((1,) if role=='download' else OPTIMISTIC):
                mean,spread=predict(model,features(t,k,o,profile))
                candidates.append({'T':t,'K':k,'O':o,'predicted_mib_s':mean,'ensemble_spread_mib_s':spread})
    if not candidates:raise ValueError('Requested threads are outside the measured candidate grid')
    highest=max(r['predicted_mib_s'] for r in candidates)
    eligible=[r for r in candidates if r['predicted_mib_s']>=highest*efficiency]
    chosen=min(eligible,key=lambda r:(r['T'],r['K']+r['O'],r['K'],r['O']))
    return {'policy':'deep-mlp','fallback':False,'role':role,'profile':profile,**chosen,
            'efficiency_threshold':efficiency,'candidates':candidates,
            'scope':model['scope'],'model_schema':model['schema'],
            'slot_effect':'下载模型只选择 T；K/O 保留对照设置' if role=='download' else '上传模型联合选择 T/K/O'}
