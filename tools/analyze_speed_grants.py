"""Independent ordinary-slot and slice-order statistics; no failed durations as speeds."""
import argparse,hashlib,json,statistics,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--packages',type=Path);a=p.parse_args()
if a.packages:sys.path.insert(0,str(a.packages))
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.font_manager import fontManager
import numpy as np
font=next(p for p in [Path('C:/Windows/Fonts/simsun.ttc'),Path('/mnt/c/Windows/Fonts/simsun.ttc')] if p.is_file())
fontManager.addfont(str(font))
home=ROOT/'experiments/data/speed-grants';rows=json.loads((home/'results.json').read_text('utf-8'))
plan=json.loads((home/'plan.json').read_text('utf-8'));assert len(rows)==len(plan['schedule'])==30

def group(factor,value):
    chosen=[r for r in rows if r['factor']==factor and r['value']==value];good=[r for r in chosen if r['success']]
    result={'value':value,'runs':len(chosen),'successes':len(good),'failed_tags':[r['tag'] for r in chosen if not r['success']]}
    for key in ['seconds','goodput_mib_s','cpu_seconds','upload_bytes']:
        v=[r[key] for r in good if r[key] is not None]
        result[key]={'median':statistics.median(v),'minimum':min(v),'maximum':max(v),'raw':v} if v else None
    return result

ks=[group('K',k) for k in [0,1,2,4,6,8,12,16]];slices=[group('slice',s) for s in ['sequential','interleave']]
eligible=[g for g in ks if g['successes']==g['runs'] and g['seconds']]
best=min(eligible,key=lambda g:g['seconds']['median'])['value'] if eligible else None
summary={'runs':len(rows),'successes':sum(r['success'] for r in rows),'file_count':plan['files'],'bytes':plan['bytes'],
         'K':ks,'slice':slices,'best_K':best,'ordinary_baseline':4,'optimistic':1,
         'best_rule':'lowest successful complete-time median among configurations completing every repeat; no resource tolerance',
         'source_sha256':hashlib.sha256((home/'results.json').read_bytes()).hexdigest()}
style={'font.family':'SimSun','font.size':10,'axes.spines.top':False,'axes.spines.right':False,
       'axes.unicode_minus':False,'pdf.fonttype':42,'svg.fonttype':'none','text.color':'black',
       'axes.labelcolor':'black','xtick.color':'black','ytick.color':'black','savefig.facecolor':'white'}
out=ROOT/'results/figures/speed';out.mkdir(parents=True,exist_ok=True)
with plt.rc_context(style):
    fig,axes=plt.subplots(1,2,figsize=(8.5,3.8),layout='constrained')
    for g in ks:
        x=g['value'];v=g['seconds']
        if v:
            axes[0].errorbar([x],[v['median']],yerr=[[v['median']-v['minimum']],[v['maximum']-v['median']]],fmt='o',color='#397d72',capsize=3)
            axes[0].scatter([x]*len(v['raw']),v['raw'],s=16,facecolor='white',edgecolor='black',zorder=4)
        if g['successes']<g['runs']:axes[0].text(x,.85,f"{g['successes']}/3完成",transform=axes[0].get_xaxis_transform(),ha='center',fontsize=8)
    axes[0].plot([g['value'] for g in ks],[g['seconds']['median'] if g['seconds'] else np.nan for g in ks],color='#397d72',lw=1)
    axes[0].set(title='（a）仅改变普通授权名额',xlabel='普通名额 K，另有乐观名额1',ylabel='完整下载耗时（秒）',xticks=[0,1,2,4,6,8,12,16],ylim=(0,None))
    for i,g in enumerate(slices):
        v=g['seconds']
        if not v:
            axes[1].text(i,.6,'未完成',transform=axes[1].get_xaxis_transform(),ha='center');continue
        axes[1].bar(i,v['median'],width=.55,color=['#bd8b54','#397d72'][i],edgecolor='black',lw=.6)
        axes[1].errorbar([i],[v['median']],yerr=[[v['median']-v['minimum']],[v['maximum']-v['median']]],fmt='none',ecolor='black',capsize=3)
        axes[1].scatter(np.linspace(i-.08,i+.08,len(v['raw'])),v['raw'],s=18,facecolor='white',edgecolor='black',zorder=4)
        axes[1].annotate(f"{v['median']:.3f}",(i,v['maximum']),xytext=(0,8),textcoords='offset points',ha='center',fontsize=9)
    axes[1].set(title='（b）仅改变块内请求顺序',ylabel='完整下载耗时（秒）',xticks=[0,1],xticklabels=['连续补齐','交错请求'],ylim=(0,None))
    axes[1].margins(y=.20)
    for ax in axes:ax.grid(axis='y',ls=':',lw=.5,color='#d7dbde');ax.set_axisbelow(True)
    fig.supxlabel('32文件、16 MiB加113字节；每档3轮。左：互惠传输；右：少供数端与200 ms延迟。',fontsize=9)
    for ext in ['png','pdf','svg']:fig.savefig(out/('10-普通授权与切片顺序的单因素对照.'+ext),dpi=400,facecolor='white')
    plt.close(fig)
summary['figure']={'name':'10-普通授权与切片顺序的单因素对照','estimator':'median','interval':'minimum to maximum',
                   'workload':'separate 32-file controlled trial; cannot merge absolute durations with 128-file primary runs'}
(ROOT/'results/speed-grants-summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'runs':summary['runs'],'successes':summary['successes'],'best_K':best},ensure_ascii=False))
