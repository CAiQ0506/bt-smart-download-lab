"""Summarize every scheduled run and export Songti scientific figures from raw data."""
import argparse,csv,hashlib,json,statistics,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--packages',type=Path);parser.add_argument('--output',type=Path,default=ROOT/'results'/'figures'/'speed')
parser.add_argument('--main-only',action='store_true')
a=parser.parse_args()
if a.packages:sys.path.insert(0,str(a.packages))
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.font_manager import fontManager
import numpy as np
font=next((p for p in [Path('C:/Windows/Fonts/simsun.ttc'),Path('/mnt/c/Windows/Fonts/simsun.ttc')] if p.is_file()),None)
if font is None:raise FileNotFoundError('Songti font is required')
fontManager.addfont(str(font))
STYLE={'font.family':'SimSun','font.size':10,'axes.labelsize':10,'axes.titlesize':11,
       'xtick.labelsize':8.5,'ytick.labelsize':9,'legend.fontsize':8,'text.color':'black',
       'axes.labelcolor':'black','xtick.color':'black','ytick.color':'black','axes.edgecolor':'black',
       'axes.linewidth':.7,'axes.spines.top':False,'axes.spines.right':False,'axes.unicode_minus':False,
       'pdf.fonttype':42,'svg.fonttype':'none','savefig.facecolor':'white','figure.facecolor':'white'}
PARTS=['main'] if a.main_only else ['main','sensitivity','ablation'];DATA={};INPUTS={}
for part in PARTS:
    home=ROOT/'experiments'/'data'/('speed-'+part)
    plan=json.loads((home/'plan.json').read_text('utf-8'));rows=json.loads((home/'results.json').read_text('utf-8'))
    assert len(rows)==len(plan['schedule']),(part,len(rows),len(plan['schedule']))
    DATA[part]=rows;INPUTS[str((home/'results.json').relative_to(ROOT))]=hashlib.sha256((home/'results.json').read_bytes()).hexdigest()
LABELS={'course-12':'课程版\n12线程','balanced':'原在线\n均衡版','deep-balanced':'原深度\n学习版',
        'speed-conservative':'新内核\n低并发','speed-max':'新内核\n固定快档','speed-auto':'速度优先\n自动调参',
        'one-block-per-peer':'每端仅\n一个块','small-window':'仅32个\n待完成片','sequential':'固定\n顺序选块','rarest':'固定\n稀缺优先'}
VARIANTS=list(LABELS)[:6]
COLORS=['#94999e','#ac8058','#c5a06e','#d2ba92','#729f90','#337b70']
SCENARIOS={'lan':'低延迟','latency':'80 ms 往返延迟','few-highrtt':'少供数端与200 ms延迟',
           'changing':'中途交换快慢','reciprocal':'实际互惠传输','rare-leave':'稀缺持有者离场'}
OUT=a.output;OUT.mkdir(parents=True,exist_ok=True);MANIFEST=[]

def group(rows):
    good=[r for r in rows if r['success']]
    result={'runs':len(rows),'successes':len(good),'failed_tags':[r['tag'] for r in rows if not r['success']],
            'raw_seconds':[r['seconds'] for r in rows],'successful_seconds':[r['seconds'] for r in good]}
    for key in ['seconds','goodput_mib_s','cpu_seconds','peak_rss_mib','target_s','upload_bytes']:
        values=[r[key] for r in good if r.get(key) is not None]
        result[key]={'median':statistics.median(values),'minimum':min(values),'maximum':max(values),'raw':values} if values else None
    return result

def finish(fig,name,description):
    for ext in ['png','pdf','svg']:fig.savefig(OUT/(name+'.'+ext),dpi=400,facecolor='white')
    MANIFEST.append({'name':name,'description':description,'estimator':'median of successful complete runs',
                     'uncertainty':'minimum to maximum; all successful raw durations plotted, failures counted separately','repeats':3,
                     'missing':'failed runs are explicit; no successful duration assigned',
                     'width_cm':fig.get_figwidth()*2.54,'height_cm':fig.get_figheight()*2.54})
    plt.close(fig)

def bars(ax,rows,variants,key='seconds'):
    groups=[group([r for r in rows if r['variant']==v]) for v in variants]
    maximum=max((g[key]['maximum'] for g in groups if g.get(key)),default=1)
    for i,(v,g) in enumerate(zip(variants,groups)):
        value=g.get(key)
        if value:
            med=value['median'];values=value['raw']
            ax.bar(i,med,width=.57,color=COLORS[VARIANTS.index(v)] if v in VARIANTS else COLORS[(i+2)%6],edgecolor='black',lw=.6,zorder=2)
            ax.errorbar([i],[med],yerr=[[med-min(values)],[max(values)-med]],fmt='none',ecolor='black',capsize=3,lw=.8,zorder=4)
            ax.scatter(np.linspace(i-.09,i+.09,len(values)),values,s=16,facecolor='white',edgecolor='black',lw=.6,zorder=5)
            ax.text(i,max(values)+maximum*.05,f'{med:.2f}',ha='center',fontsize=8)
        if g['successes']<g['runs']:
            ax.text(i,.85,f"{g['successes']}/{g['runs']}完成",transform=ax.get_xaxis_transform(),ha='center',fontsize=8)
            if not value:ax.text(i,.72,'未完成',transform=ax.get_xaxis_transform(),ha='center',fontsize=8)
    ax.set_xticks(range(len(variants)),[LABELS[v] for v in variants]);ax.set_ylim(0,maximum*1.24)
    ax.set_xlim(-.6,len(variants)-.4)
    ax.grid(axis='y',color='#d7dbde',ls=':',lw=.5);ax.set_axisbelow(True)
    return groups

summary={'objective':'download speed first','formal_trials':sum(len(v) for v in DATA.values()),'parts':{},'main':{},'source_sha256':INPUTS}
for part,rows in DATA.items():summary['parts'][part]={'runs':len(rows),'successes':sum(r['success'] for r in rows)}
for scenario in SCENARIOS:
    rr=[r for r in DATA['main'] if r['scenario']==scenario]
    if rr:summary['main'][scenario]={v:group([r for r in rr if r['variant']==v]) for v in VARIANTS}

with plt.rc_context(STYLE):
    fig,axes=plt.subplots(2,2,figsize=(8.5,5.9),layout='constrained')
    for ax,scenario,panel in zip(axes.flat,['lan','latency','few-highrtt','changing'],'abcd'):
        bars(ax,[r for r in DATA['main'] if r['scenario']==scenario],VARIANTS)
        ax.set(title=f'（{panel}）{SCENARIOS[scenario]}',ylabel='完整下载耗时（秒）')
    fig.supxlabel('128文件、64 MiB加113字节；每组3次独立运行。圆点为实测，误差线为最小至最大值。',fontsize=9)
    finish(fig,'01-速度优先与前期版本对比','四种受控供数条件下的全量校验下载耗时，不合并前期不同传输模型的数据。')

    fig,axes=plt.subplots(1,2,figsize=(8.5,3.8),layout='constrained')
    bars(axes[0],[r for r in DATA['main'] if r['scenario']=='reciprocal'],VARIANTS)
    axes[0].set(title='（a）实际互惠传输',ylabel='成功下载耗时（秒）')
    matrix=np.array([[summary['main'][s][v]['successes'] for v in VARIANTS] for s in list(summary['main'])])
    axes[1].imshow(matrix,vmin=0,vmax=3,cmap=matplotlib.colors.ListedColormap(['#f4e8d8','#dfcfb4','#b9cebf','#88b2a1']),aspect='auto')
    axes[1].set_xticks(range(6),[LABELS[v] for v in VARIANTS],fontsize=8)
    short={'lan':'低延迟','latency':'80 ms延迟','few-highrtt':'少来源与\n200 ms延迟','changing':'交换快慢','reciprocal':'互惠传输'}
    axes[1].set_yticks(range(5),[short[s] for s in summary['main']],fontsize=8)
    axes[1].set_xticks(np.arange(-.5,6,1),minor=True);axes[1].set_yticks(np.arange(-.5,5,1),minor=True)
    axes[1].grid(which='minor',color='white',linewidth=1);axes[1].tick_params(which='minor',bottom=False,left=False)
    for (i,j),value in np.ndenumerate(matrix):axes[1].text(j,i,f'{value}/3',ha='center',va='center',color='black',fontsize=9)
    axes[1].set_title('（b）五类条件的完成轮次')
    fig.supxlabel('未完成轮次仅以完成数和文字标注，不赋值为零秒，不参与成功耗时中位数。',fontsize=9)
    finish(fig,'02-互惠下载与完整性验收','互惠连接使用部分位图和实际上传；完整性优先于速度排名。')

    fig,axes=plt.subplots(1,2,figsize=(8.5,3.4),layout='constrained')
    for ax,key,title,y in zip(axes,['cpu_seconds','peak_rss_mib'],['累计CPU代价','峰值内存'],['累计CPU时间（秒）','峰值RSS（MiB）']):
        bars(ax,[r for r in DATA['main'] if r['scenario']=='lan'],VARIANTS,key)
        ax.set(title=title,ylabel=y)
    fig.supxlabel('资源作为次要结果报告；CPU为各原生线程累计值，未把网络模拟器CPU计入客户端。',fontsize=9)
    finish(fig,'03-速度优先的资源代价','同一低延迟负载下的速度优先资源消耗，不使用资源门槛挑选速度结果。')

    if a.main_only:
        summary['figures']=MANIFEST
        (ROOT/'results'/'speed-main-summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
        (OUT/'图表来源与统计.json').write_text(json.dumps({'figures':MANIFEST,'source_sha256':INPUTS},ensure_ascii=False,indent=2),encoding='utf-8')
        print(json.dumps({'output':str(OUT),'trials':summary['formal_trials'],'figures':len(MANIFEST)},ensure_ascii=False))
        raise SystemExit(0)

    pool=[r for r in DATA['main'] if r['variant']=='speed-auto' and r['scenario']=='few-highrtt' and r['success']]
    selected=sorted(pool,key=lambda r:r['seconds'])[len(pool)//2]
    home=ROOT/'experiments/data/speed-main/trials'/selected['tag']
    states=json.loads((home/'controller.json').read_text('utf-8'))
    decisions=json.loads((home/'decisions.json').read_text('utf-8'))
    summary['trajectory']={'tag':selected['tag'],'selection':'complete time median of three independent successful runs',
                           'decisions':len(decisions),'parameter_values':{k:sorted({s[k] for s in states})
                            for k in ['peers_target','threads_target','blocks_target','slices_target','regular_optimized','piece_strategy','slice_strategy']}}
    x=[s['seconds'] for s in states]
    fig,axes=plt.subplots(3,1,figsize=(8.5,5.2),layout='constrained',sharex=True)
    # Non-overlapping half-second bins preserve every zero window without moving averages.
    bins={}
    for s in states:bins.setdefault(int(s['seconds']/.5),[]).append(s)
    xx=[(b+.5)*.5 for b in sorted(bins)]
    for key,label,color,ls in [('received_mib_s','接收载荷',COLORS[1],':'),('verified_mib_s','校验通过',COLORS[5],'-')]:
        axes[0].plot(xx,[statistics.mean(s[key] for s in bins[b]) for b in sorted(bins)],label=label,color=color,ls=ls,lw=1.2)
    axes[0].set_ylabel('窗口速率（MiB/s）');axes[0].legend(loc='lower right',frameon=False)
    for ax,target,actual,title in [(axes[1],'peers_target','peers_active','下载来源'),(axes[2],'threads_target','threads_actual','工作线程')]:
        ax.step(x,[s[target] for s in states],where='post',label='目标上限',color=COLORS[1],ls='--')
        ax.step(x,[s[actual] for s in states],where='post',label='实际活动',color=COLORS[5]);ax.set_ylabel(title+'数');ax.legend(loc='lower right',frameon=False)
    for ax in axes:ax.set_ylim(bottom=0);ax.grid(axis='y',ls=':',lw=.5,color='#d7dbde')
    axes[-1].set_xlabel('客户端启动后的时间（秒）')
    fig.supxlabel('单轮轨迹，非重复均值；速率按不重叠0.5秒窗口汇总，参数保留原始阶梯。',fontsize=9)
    finish(fig,'04-实时速度反馈与线程来源调整','展示中位耗时单轮的真实原生控制状态，区别目标和实际数量。')

    fig,axes=plt.subplots(3,1,figsize=(8.5,5.2),layout='constrained',sharex=True)
    grant_pool=[r for r in DATA['main'] if r['variant']=='speed-auto' and r['scenario']=='reciprocal' and r['success']]
    grant_selected=sorted(grant_pool,key=lambda r:r['seconds'])[len(grant_pool)//2]
    states=json.loads((ROOT/'experiments/data/speed-main/trials'/grant_selected['tag']/'controller.json').read_text('utf-8'))
    summary['grant_trajectory']={'tag':grant_selected['tag'],'selection':'median complete time among reciprocal runs'}
    x=[s['seconds'] for s in states]
    for ax,target,actual,title in [(axes[0],'blocks_target','blocks_active','数据块数'),(axes[1],'slices_target','slices_pending','待完成切片数'),(axes[2],'regular_optimized','granted','普通名额与总授权')]:
        ax.step(x,[s[target] for s in states],where='post',label='目标配置',color=COLORS[1],ls='--')
        ax.step(x,[s[actual] for s in states],where='post',label='实际状态',color=COLORS[5]);ax.set_ylabel(title);ax.set_ylim(bottom=0);ax.legend(loc='lower right',frameon=False);ax.grid(axis='y',ls=':',lw=.5,color='#d7dbde')
    axes[-1].axhline(4,lw=.7,ls=':',color='black');axes[-1].set_xlabel('客户端启动后的时间（秒）')
    fig.supxlabel('实际互惠传输单轮轨迹；虚线为配置，实线为实际量，点线为普通名额初值4。',fontsize=9)
    finish(fig,'05-数据块切片及普通名额实时变化','普通名额初值4和优化后名额是同一变量的前后值；O仍单独固定为1。')

    fig,axes=plt.subplots(1,2,figsize=(8.5,3.6),layout='constrained')
    summary['threads']={}
    for ax,scenario in zip(axes,['lan','few-highrtt']):
        records=[]
        for t in [1,2,4,8,12,16]:
            gg=group([r for r in DATA['sensitivity'] if r['variant']=='thread-scan' and r['scenario']==scenario and r['T']==t]);gg['T']=t;records.append(gg)
            if gg['seconds']:
                z=gg['seconds'];ax.errorbar([t],[z['median']],yerr=[[z['median']-z['minimum']],[z['maximum']-z['median']]],fmt='o',color=COLORS[5],capsize=3)
                ax.scatter([t]*len(z['raw']),z['raw'],s=14,facecolor='white',edgecolor='black',zorder=4)
        ax.plot([r['T'] for r in records],[r['seconds']['median'] if r['seconds'] else np.nan for r in records],color=COLORS[5],lw=1)
        ax.set(title=SCENARIOS[scenario],xlabel='工作线程数',ylabel='完整下载耗时（秒）',xticks=[1,2,4,8,12,16],ylim=(0,None));ax.grid(axis='y',ls=':',lw=.5,color='#d7dbde')
        summary['threads'][scenario]=records
    fig.supxlabel('同一新内核、高并发管线，每档三轮；仅按完整耗时比较，不采用95%或98%资源折中。',fontsize=9)
    finish(fig,'06-速度目标下的线程扫描','峰值候选来自当前有限网格，微小重叠差异不作普遍最优解释。')

    fig,axes=plt.subplots(1,2,figsize=(8.5,3.6),layout='constrained');records=[]
    for s in [16,32,64,128,256,512]:
        rows=[r for r in DATA['sensitivity'] if r['variant']=='slice-scan' and r['S']==s];gg=group(rows);gg['S']=s;records.append(gg)
        if gg['seconds']:
            z=gg['seconds'];axes[0].errorbar([s],[z['median']],yerr=[[z['median']-z['minimum']],[z['maximum']-z['median']]],fmt='o',color=COLORS[5],capsize=3)
            axes[0].scatter([s]*len(z['raw']),z['raw'],s=14,facecolor='white',edgecolor='black',zorder=4)
        peaks=[r['max_pending_slices'] for r in rows if r['success']];axes[1].scatter([s]*len(peaks),peaks,color=COLORS[1],s=20)
    axes[0].plot([r['S'] for r in records],[r['seconds']['median'] if r['seconds'] else np.nan for r in records],color=COLORS[5])
    for ax in axes:ax.set_xscale('log',base=2);ax.set_xticks([16,32,64,128,256,512],map(str,[16,32,64,128,256,512]));ax.set_ylim(bottom=0);ax.set_xlabel('全局待完成切片上限');ax.grid(axis='y',ls=':',lw=.5,color='#d7dbde')
    axes[0].set_ylabel('完整下载耗时（秒）');axes[1].set_ylabel('实际待完成切片峰值')
    fig.supxlabel('少供数端与200 ms延迟；线程固定8、块上限32，实际数量受可用来源和任务阶段约束。',fontsize=9)
    summary['slices']=records;finish(fig,'07-切片窗口上限与实际在途量','目标上限与实际未完成请求不同；零起始纵轴保留耗时差异量级。')

    fig,axes=plt.subplots(1,2,figsize=(8.5,3.6),layout='constrained')
    bars(axes[0],[r for r in DATA['ablation'] if r['scenario']=='few-highrtt'],['one-block-per-peer','small-window','speed-max'])
    axes[0].set(title='（a）块流水线与切片窗口',ylabel='完整下载耗时（秒）')
    bars(axes[1],[r for r in DATA['ablation'] if r['scenario']=='rare-leave'],['sequential','rarest','speed-auto'])
    axes[1].set(title='（b）稀缺持有者两秒后离场',ylabel='成功下载耗时（秒）')
    if not any(r['success'] for r in DATA['ablation'] if r['scenario']=='rare-leave'):
        axes[1].set_yticks([]);axes[1].set_ylabel('无成功耗时可统计')
    fig.supxlabel('单块限制也限制可达在途量，不能把两者收益简单相加；自动版包含联合调参。',fontsize=9)
    finish(fig,'08-流水线与选择策略对照','同一新执行层下的机制对照，完整保留稀缺离场场景的失败。')

    fig,axes=plt.subplots(1,2,figsize=(8.5,3.6),layout='constrained')
    for ax,scenario in zip(axes,['few-highrtt','reciprocal']):
        rr=[r for r in DATA['main'] if r['scenario']==scenario and r['variant']=='speed-auto']
        for index,row in enumerate(rr):
            if not row['success']:continue
            ss=json.loads((ROOT/'experiments/data/speed-main/trials'/row['tag']/'controller.json').read_text('utf-8'))
            tt=[s['seconds'] for s in ss];aa=[s['arm'] for s in ss]
            ax.step(tt,aa,where='post',label=f'第{row["repeat"]}轮',lw=1.1,color=[COLORS[1],COLORS[4],COLORS[5]][index],linestyle=['-','--',':'][index])
        ax.set(title=SCENARIOS[scenario],xlabel='客户端启动后的时间（秒）',ylabel='联合配置编号',yticks=[2,3,4,5]);ax.legend(loc='lower right',frameon=False);ax.grid(axis='y',ls=':',lw=.5,color='#d7dbde')
    fig.supxlabel('三条线分别为独立实测；配置编号不表示速度排序，不把单次最终选择称为永久最佳。',fontsize=9)
    finish(fig,'09-重复实验中的联合配置选择','保留逐轮调参轨迹，展示噪声、任务阶段和选择差异。')

summary['ablation']={}
for scenario in ['few-highrtt','rare-leave','reciprocal']:
    summary['ablation'][scenario]={v:group([r for r in DATA['ablation'] if r['scenario']==scenario and r['variant']==v])
                                  for v in sorted({r['variant'] for r in DATA['ablation'] if r['scenario']==scenario})}
summary['figures']=MANIFEST
(ROOT/'results'/'speed-summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
records=[]
for scenario,methods in summary['main'].items():
    for method,g in methods.items():records.append({'scenario':scenario,'variant':method,'runs':g['runs'],'successes':g['successes'],
        'median_seconds':g['seconds']['median'] if g['seconds'] else None,'median_mib_s':g['goodput_mib_s']['median'] if g['goodput_mib_s'] else None,
        'minimum_seconds':g['seconds']['minimum'] if g['seconds'] else None,'maximum_seconds':g['seconds']['maximum'] if g['seconds'] else None})
with (OUT/'实测对比数据.csv').open('w',encoding='utf-8-sig',newline='') as stream:
    writer=csv.DictWriter(stream,fieldnames=list(records[0]));writer.writeheader();writer.writerows(records)
(OUT/'图表来源与统计.json').write_text(json.dumps({'figures':MANIFEST,'source_sha256':INPUTS},ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'output':str(OUT),'trials':summary['formal_trials'],'parts':summary['parts'],'figures':len(MANIFEST)},ensure_ascii=False))
