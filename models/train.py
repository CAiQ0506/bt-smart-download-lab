"""Train a small 6→16→8→1 ReLU MLP ensemble on actual native TCP trials.

Repeat 1 trains, repeat 2 selects the epoch, repeats 1+2 refit, repeat 3 tests.
The split is by complete trial. All windows of one trial stay in that trial.
"""
import argparse,copy,hashlib,json,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from models.selector import features,predict,recommend

def initialize(np,seed):
    rng=np.random.default_rng(seed);dims=[6,16,8,1]
    return [[rng.normal(0,(2/dims[i])**.5,(dims[i],dims[i+1])),np.zeros(dims[i+1])]
            for i in range(len(dims)-1)]

def forward(np,layers,x):
    h=x;cache=[]
    for i,(w,b) in enumerate(layers):
        z=h@w+b;cache.append((h,z));h=np.maximum(z,0) if i<len(layers)-1 else z
    return h,cache

def gradients(np,layers,x,y,l2):
    output,cache=forward(np,layers,x)
    delta=2*(output-y)/len(x);grads=[]
    for i in reversed(range(len(layers))):
        h,z=cache[i];w,b=layers[i]
        if i<len(layers)-1:delta=delta*(z>0)
        grads.append([h.T@delta+2*l2*w,delta.sum(axis=0)])
        delta=delta@w.T
    return float(np.mean((output-y)**2)),list(reversed(grads))

def fit(np,x,y,vx,vy,seed,epochs=2500,chosen_epoch=None):
    layers=initialize(np,seed)
    first=[[np.zeros_like(p) for p in layer] for layer in layers]
    second=copy.deepcopy(first);history=[];best=float('inf');best_epoch=0;best_layers=None
    for epoch in range(1,(chosen_epoch or epochs)+1):
        loss,grads=gradients(np,layers,x,y,.0005)
        for i,layer in enumerate(layers):
            for j,param in enumerate(layer):
                first[i][j]=.9*first[i][j]+.1*grads[i][j]
                second[i][j]=.999*second[i][j]+.001*grads[i][j]**2
                param-=.003*(first[i][j]/(1-.9**epoch))/(np.sqrt(second[i][j]/(1-.999**epoch))+1e-8)
        val=float(np.mean((forward(np,layers,vx)[0]-vy)**2))
        if epoch==1 or epoch%10==0:history.append({'epoch':epoch,'train_mse':loss,'validation_mse':val})
        if val<best-1e-6:best=val;best_epoch=epoch;best_layers=copy.deepcopy(layers)
        if chosen_epoch is None and epoch-best_epoch>=250:break
    if chosen_epoch is None:return best_layers,best_epoch,history
    return layers,chosen_epoch,history

def train_role(np,role,out,data_root):
    part='download' if role=='download' else 'joint'
    path=data_root/part/'results.json'
    records=json.loads(path.read_text(encoding='utf-8'))
    expected=54 if role=='download' else 162
    if len(records)!=expected or not all(r['success'] for r in records):
        raise ValueError(f'{role}: expected {expected} successful complete trials, found {len(records)}')
    x=np.asarray([features(r['T'],r['K'],r['O'],r['scenario']) for r in records],float)
    y=np.asarray([r['window_mib_s'] for r in records],float)[:,None]
    split=np.asarray([r['repeat'] for r in records]);train=split==1;valid=split==2;test=split==3
    input_mean=x[~test].mean(axis=0);input_scale=x[~test].std(axis=0);input_scale[input_scale<1e-8]=1
    output_mean=float(y[~test].mean());output_scale=max(.1,float(y[~test].std()))
    xx=(x-input_mean)/input_scale;yy=(y-output_mean)/output_scale
    members=[];histories=[]
    for seed in [17,43,91]:
        _,epoch,history=fit(np,xx[train],yy[train],xx[valid],yy[valid],seed)
        final,_,_=fit(np,xx[~test],yy[~test],xx[valid],yy[valid],seed,chosen_epoch=epoch)
        members.append({'seed':seed,'selected_epoch':epoch,
                        'layers':[{'weight':w.tolist(),'bias':b.tolist()} for w,b in final]})
        histories.append({'seed':seed,'history':history})
    model={'schema':'bt-mlp-v1','architecture':[6,16,8,1],'activations':['relu','relu','linear'],
           'role':role,'input_mean':input_mean.tolist(),'input_scale':input_scale.tolist(),
           'output_mean':output_mean,'output_scale':output_scale,'members':members,
           'features':['log2_T_over_4','K_over_8','O_over_2','profile_uniform','profile_heterogeneous','profile_changing'],
           'scope':'同一 80 文件载荷、12 个本机 TCP Peer、已知场景、有限候选档位；不保证公网或未见网络泛化',
           'source_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),
           'split':{'train_repeats':[1,2],'epoch_selection_repeat':2,'test_repeat':3,
                    'unit':'complete native TCP trial; no trial is split into windows'}}
    predictions=np.asarray([predict(model,list(row))[0] for row in x[test]])
    truth=y[test,0];err=predictions-truth
    model['test']={'n':len(truth),'mae_mib_s':float(abs(err).mean()),'rmse_mib_s':float(np.sqrt((err**2).mean())),
                   'r_squared':float(1-(err**2).sum()/max(1e-9,((truth-truth.mean())**2).sum())),
                   'predictions':predictions.tolist(),'observed':truth.tolist(),
                   'trial_tags':[r['tag'] for r in records if r['repeat']==3]}
    (out/(role+'.json')).write_text(json.dumps(model,ensure_ascii=False,indent=2),encoding='utf-8')
    (out/(role+'-learning.json')).write_text(json.dumps(histories,indent=2),encoding='utf-8')
    return {'role':role,'epochs':[m['selected_epoch'] for m in members],**{k:v for k,v in model['test'].items()
            if k not in ['predictions','observed','trial_tags']}}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--packages',type=Path)
    p.add_argument('--data',type=Path,default=ROOT/'experiments'/'data')
    p.add_argument('--output',type=Path,default=ROOT/'models');a=p.parse_args()
    if a.packages:sys.path.insert(0,str(a.packages))
    import numpy as np
    a.output.mkdir(exist_ok=True,parents=True)
    start=time.perf_counter()
    result=[train_role(np,role,a.output,a.data) for role in ['download','upload']]
    picks={role:{profile:recommend(role,profile,a.output) for profile in
                  (['uniform','heterogeneous','changing'] if role=='download' else ['uniform','changing'])}
           for role in ['download','upload']}
    summary={'training':result,'recommendations':picks,'training_seconds':time.perf_counter()-start,
             'execution':'CPU; deterministic NumPy forward/backprop and Adam; includes both role ensembles'}
    (a.output/'training-summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'training':result,'picks':{role:{p:{k:r[k] for k in ['T','K','O','predicted_mib_s']}
        for p,r in values.items()} for role,values in picks.items()}},ensure_ascii=False))
if __name__=='__main__':main()
