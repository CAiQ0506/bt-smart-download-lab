"""Audit and plot actual protocol experiments; keep failures and raw trials."""
import argparse,csv,json,math,statistics,sys
from collections import defaultdict
from pathlib import Path

p=argparse.ArgumentParser();p.add_argument('study',type=Path);p.add_argument('--packages',type=Path)
a=p.parse_args()
if a.packages:sys.path.insert(0,str(a.packages))
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.font_manager import FontProperties,fontManager
import numpy as np

root=a.study.resolve();out=root.parent/'figures';out.mkdir(exist_ok=True)
phases=['download','old-four','sync-ablation','explore-ablation','threads','unchoke','public']
data={name:json.loads((root/name/'results.json').read_text(encoding='utf-8')) for name in phases}
manifest={name:json.loads((root/name/'manifest.json').read_text(encoding='utf-8')) for name in phases}
upload_audit=[]
for r in data['unchoke']:
    # Enforce the predeclared observation window using receiver timestamps.
    # Keep late buffered bytes in the raw records, outside the fixed-window rate.
    observed=[0]*12
    for event in csv.DictReader((root/'unchoke/trials'/r['tag']/'wire.csv').open()):
        if event['direction']=='upload' and 0<=float(event['seconds'])<=7.5:
            observed[int(event['peer'])]+=int(event['bytes'])
    raw=r['upload_bytes'];r['upload_bytes']=sum(observed);r['upload_per_peer']=observed
    r['upload_mib_s']=sum(observed)/1048576/7.5
    upload_audit.append(dict(tag=r['tag'],window_s=7.5,raw_bytes=raw,within_window_bytes=sum(observed),
                             after_window_bytes=raw-sum(observed),effective_mib_s=r['upload_mib_s']))
(root.parent/'上传窗口复核.json').write_text(json.dumps(upload_audit,indent=2),encoding='utf-8')
assert all(len(set(x['client_hashes']['smart'] for x in manifest.values()))==1 for _ in [0])
for name,rows in data.items():
    for r in rows:
        assert not r['errors'] and r['unavailable_requests']==0,(name,r)
        if r['success'] and name!='unchoke':
            assert r['matched_files']==manifest[name]['files'] and r['verified_pieces']==manifest[name]['pieces']
        assert not (r['success'] and r['timed_out'])

labels={'old-4':'旧版 4 线程','old-12':'旧版 12 线程','previous':'原选片策略',
 'fixed':'新内核固定 4 线程','intelligent':'在线智能调度','no-priority':'关闭优先级',
 'all-sync':'同步全部文件','no-explore':'关闭后续随机探索','fifo':'瞬时速率授权'}
colors=['#B77942','#6D8798','#4B7C73','#BF9660','#8B7185']
font_path=Path('C:/Windows/Fonts/simsun.ttc')
if not font_path.is_file():font_path=Path('/mnt/c/Windows/Fonts/simsun.ttc')
fontManager.addfont(str(font_path));font=FontProperties(fname=str(font_path)).get_name()
plt.rcParams.update({'font.family':font,'font.size':15,'axes.titlesize':16,'axes.labelsize':14,
 'text.color':'black','axes.labelcolor':'black','xtick.color':'black','ytick.color':'black',
 'axes.edgecolor':'black','axes.spines.top':False,'axes.spines.right':False,
 'axes.unicode_minus':False,'pdf.fonttype':42,'figure.facecolor':'white','savefig.facecolor':'white'})

def save(fig,name):
    for extension in ['png','pdf']:fig.savefig(out/f'{name}.{extension}',dpi=300,bbox_inches='tight',pad_inches=.12)
    plt.close(fig)
def stats(values):
    values=[v for v in values if v is not None]
    return dict(n=len(values),median=statistics.median(values) if values else None,
                mean=statistics.mean(values) if values else None,sd=statistics.stdev(values) if len(values)>1 else 0)
def aggregate(rows):
    return dict(runs=len(rows),success=sum(r['success'] for r in rows),timeouts=sum(r['timed_out'] for r in rows),
        seconds=stats([r['seconds'] for r in rows if r['success']]),target=stats([r['target_s'] for r in rows]),
        goodput=stats([r['goodput_mib_s'] for r in rows if r['success']]),upload=stats([r['upload_mib_s'] for r in rows if r['success']]),
        cpu=stats([r['cpu_seconds'] for r in rows if r['success']]),rss=stats([r['peak_rss_mib'] for r in rows if r['success']]),
        duplicate_bytes=sum(r['duplicate_wire_bytes'] for r in rows))
def sets(rows,keys):
    groups=defaultdict(list)
    for r in rows:groups[tuple(r[k] for k in keys)].append(r)
    return groups
def raw_bar(ax,rows,categories,key,title,ylabel):
    for i,name in enumerate(categories):
        selected=[r for r in rows if r['variant']==name]
        values=[r[key] for r in selected if r[key] is not None and (key=='target_s' or r['success'])]
        if values:
            mean=statistics.mean(values);sd=statistics.stdev(values) if len(values)>1 else 0
            ax.bar(i,mean,color=colors[i%len(colors)],width=.6,edgecolor='black',linewidth=.5)
            ax.errorbar(i,mean,yerr=sd,color='black',capsize=3,lw=.8,fmt='none')
            ax.scatter([i-.07+(j*.07) for j in range(len(values))],values,color='black',s=11,zorder=4)
        failed=sum(not r['success'] for r in selected)
        if failed and key=='seconds':
            deadline=max(r['seconds'] for r in selected)
            ax.scatter([i],[deadline],marker='^',color='black',s=34,zorder=5)
            ax.text(i,deadline+.5,f'{failed}/{len(selected)} 未完成',ha='center',fontsize=8)
    ax.set(xticks=range(len(categories)),xticklabels=[labels[x] for x in categories],ylabel=ylabel,title=title,ylim=(0,None))
    ax.tick_params(axis='x',labelsize=8)

scenarios=['uniform','heterogeneous','changing','rare-leave']
scenario_names={'uniform':'供数速度一致','heterogeneous':'供数速度不同','changing':'下载中交换快慢条件','rare-leave':'稀缺分片持有者离场'}
categories=['old-12','previous','fixed','intelligent','no-priority']
fig,axes=plt.subplots(2,2,figsize=(12.0,8.2),layout='constrained')
for ax,scenario in zip(axes.flat,scenarios):
    raw_bar(ax,[r for r in data['download'] if r['scenario']==scenario],categories,'seconds',scenario_names[scenario],'全量完成耗时（秒）')
fig.supxlabel('柱：成功轮次均值；误差线：样本标准差；点：实测；三角：未完成轮次的观测截止点。每组 3 轮。',fontsize=9)
save(fig,'download-comparison')

fig,axes=plt.subplots(1,2,figsize=(11.5,4.3),layout='constrained')
for ax,scenario in zip(axes,['uniform','heterogeneous']):
    raw_bar(ax,[r for r in data['download'] if r['scenario']==scenario],categories,'target_s',scenario_names[scenario],'高优先级文件通过相关分片校验的时间（秒）')
fig.supxlabel('目标为种子文件列表末尾的文件；新策略将其权重设为 7，其余为 1。每组 3 轮。',fontsize=9)
save(fig,'priority-comparison')

unchoke_summary=[]
fig,ax=plt.subplots(figsize=(8.4,4.6),layout='constrained')
for policy,color,marker,label in [('fifo',colors[0],'s','优化前模型：单窗口速率'),('fixed',colors[2],'o','优化后：EWMA 速率')]:
    x=[];y=[];sd=[];groups=[]
    for k in [1,2,4,6,8]:
        rows=[r for r in data['unchoke'] if r['variant']==policy and r['regular']==str(k)]
        summary=aggregate(rows);groups.append(dict(regular=k,**summary));x.append(k);y.append(summary['upload']['mean']);sd.append(summary['upload']['sd'])
        ax.scatter([k]*len(rows),[r['upload_mib_s'] for r in rows],s=12,color='black',alpha=.3)
    ax.errorbar(x,y,yerr=sd,color=color,lw=1.8,marker=marker,ms=5,capsize=3,label=label)
    fastest=max(groups,key=lambda r:r['upload']['median'])
    recommended=min([r for r in groups if r['upload']['median']>=fastest['upload']['median']*.95],key=lambda r:r['regular'])
    unchoke_summary.append(dict(policy=policy,fastest=fastest['regular'],recommended=recommended['regular'],groups=groups))
ax.axhline(4,color='black',ls='--',lw=.8,label='应用层总发送上限 4 MiB/s（含消息头）')
ax.set(xlabel='普通非阻塞名额 K（另固定 1 个探索名额）',ylabel='接收端校验通过的上传吞吐（MiB/s）',xticks=[1,2,4,6,8],ylim=(0,4.5),title='普通非阻塞 Peer 数量优化前后对照')
ax.legend(loc='lower right',frameon=False,fontsize=8)
fig.supxlabel('12 个真实 TCP 接收端，容量固定且不同；同一新内核；每档 7.5 秒、重复 3 轮。',fontsize=9)
save(fig,'regular-slots')

thread_groups=[]
fig,axes=plt.subplots(1,2,figsize=(11.5,4.2),layout='constrained')
for n in [1,2,4,8,12,16]:thread_groups.append(dict(workers=n,**aggregate([r for r in data['threads'] if r['workers']==str(n)])))
for ax,metric,color,ylabel,title in [(axes[0],'seconds',colors[0],'完整下载耗时（秒）','新内核线程数扫描'),(axes[1],'rss',colors[2],'客户端峰值 RSS（MiB）','额外线程的内存开销')]:
    xs=[r['workers'] for r in thread_groups];ys=[r[metric]['mean'] for r in thread_groups];sd=[r[metric]['sd'] for r in thread_groups]
    ax.errorbar(xs,ys,yerr=sd,marker='o',color=color,lw=1.8,capsize=3)
    ax.set(xlabel='实际 pthread 工作线程数',ylabel=ylabel,title=title,xticks=xs)
    key='seconds' if metric=='seconds' else 'peak_rss_mib'
    for n in xs:ax.scatter([n]*3,[r[key] for r in data['threads'] if r['workers']==str(n)],s=12,color='black',alpha=.35)
save(fig,'thread-scan')
fastest_thread=max(thread_groups,key=lambda r:r['goodput']['median'])
recommended_thread=min([r for r in thread_groups if r['goodput']['median']>=fastest_thread['goodput']['median']*.95],key=lambda r:r['workers'])

selected=[r for r in data['download'] if r['variant']=='intelligent' and r['scenario']=='changing' and r['success']]
representative=sorted(selected,key=lambda r:r['seconds'])[len(selected)//2]
states=json.loads((root/'download/trials'/representative['tag']/'states.json').read_text())
values=np.array([[float(v) for v in row] for row in states])
fig,axes=plt.subplots(2,1,figsize=(9.2,6.2),layout='constrained',sharex=True)
axes[0].step(values[:,0],values[:,1],where='post',color=colors[0],label='实际存活工作线程')
axes[0].set(ylabel='工作线程数',yticks=[1,2,4,8,12,16],title='在线控制轨迹 代表性一轮')
axes[1].plot(values[:,0],values[:,4]/1048576,color=colors[2],lw=1,label='约 0.1 秒窗口的接收速率')
axes[1].set(xlabel='客户端调度起点后的时间（秒）',ylabel='接收速率（MiB/s）')
for ax in axes:ax.axvline(2,color='black',ls='--',lw=.8);ax.legend(loc='upper right',frameon=False,fontsize=8)
fig.supxlabel('虚线附近交换两组 Peer 的服务间隔；曲线保留原始窗口波动，未平滑。',fontsize=9)
save(fig,'online-trajectory')

fig,axes=plt.subplots(1,3,figsize=(12,4.2),layout='constrained')
raw_bar(axes[0],[r for r in data['download'] if r['scenario']=='heterogeneous' and r['variant']=='fixed']+data['sync-ablation'],['all-sync','fixed'],'seconds','只改变文件同步范围','完整耗时（秒）')
raw_bar(axes[1],[r for r in data['download'] if r['scenario']=='changing' and r['variant']=='intelligent']+data['explore-ablation'],['no-explore','intelligent'],'seconds','关闭后续探索','完整耗时（秒）')
raw_bar(axes[2],[r for r in data['download'] if r['scenario']=='uniform' and r['variant'] in ('no-priority','intelligent')],['no-priority','intelligent'],'target_s','关闭文件优先级','目标文件时间（秒）')
save(fig,'ablation')

fig,axes=plt.subplots(1,2,figsize=(11.5,4.3),layout='constrained')
raw_bar(axes[0],data['public'],['old-12','fixed','intelligent'],'seconds','公开种子 397 个文件','完整耗时（秒）')
raw_bar(axes[1],data['public'],['old-12','fixed','intelligent'],'target_s','列表末尾文件的完成时间','目标文件时间（秒）')
fig.supxlabel('原种子 info 字典不变；16 个本机 Peer；每 16 KiB 服务等待 1 ms；每种实现 3 轮。',fontsize=9)
save(fig,'public-397')

fig,axes=plt.subplots(1,2,figsize=(11.5,4.2),layout='constrained')
raw_bar(axes[0],data['public'],['old-12','fixed','intelligent'],'cpu_seconds','397 文件客户端 CPU 消耗','CPU 时间（秒）')
raw_bar(axes[1],data['public'],['old-12','fixed','intelligent'],'peak_rss_mib','397 文件客户端内存消耗','峰值 RSS（MiB）')
save(fig,'resources')

auto_upload=[r for r in data['unchoke'] if r['regular']=='auto']
auto_chosen=[]
fig,axes=plt.subplots(1,2,figsize=(11.5,4.2),layout='constrained')
for row in auto_upload:
    grants=np.array([[float(v) for v in entry] for entry in json.loads((root/'unchoke/trials'/row['tag']/'grants.json').read_text())])
    axes[0].step(grants[:,0],grants[:,1],where='post',alpha=.7,label=f'第 {row["repeat"]} 轮')
    auto_chosen.append(int(grants[-1,1]))
axes[0].set(xlabel='客户端调度时间（秒）',ylabel='普通非阻塞名额 K',title='普通授权名额在线选择',yticks=[1,2,4,6,8]);axes[0].legend(loc='lower right',frameon=False,fontsize=8)
for policy,item in zip(['fifo','fixed'],unchoke_summary):
    rows=[r for r in data['unchoke'] if r['variant']==policy and r['regular']==str(item['recommended'])]
    amounts=np.array([r['upload_per_peer'] for r in rows])/1048576
    means=amounts.mean(axis=0);sd=amounts.std(axis=0,ddof=1)
    shift=-.17 if policy=='fifo' else .17
    axes[1].bar(np.arange(12)+shift,means,width=.32,color=colors[0 if policy=='fifo' else 2],label=('单窗基线' if policy=='fifo' else 'EWMA')+f' K={item["recommended"]}')
    axes[1].errorbar(np.arange(12)+shift,means,yerr=sd,color='black',capsize=2,fmt='none',lw=.6)
axes[1].set(xlabel='接收端编号',ylabel='7.5 秒内收到并核验的数据（MiB）',title='吞吐与分配的关系',xticks=range(12));axes[1].legend(loc='upper right',frameon=False,fontsize=8)
save(fig,'grants-and-fairness')

fig,axes=plt.subplots(1,2,figsize=(11.5,4.2),layout='constrained')
for ax,label in zip(axes,['old-12','intelligent']):
    candidates=sorted([r for r in data['download'] if r['variant']==label and r['scenario']=='uniform'],key=lambda r:r['seconds'])
    row=candidates[len(candidates)//2]
    events=list(csv.DictReader((root/'download/trials'/row['tag']/'wire.csv').open()))
    target_end=manifest['download']['bytes'];target_start=sum(f['bytes'] for f in manifest['download']['files_sha256'][:-1])
    target_set=set(range(target_start//262144,(target_end-1)//262144+1))
    for is_target,color,marker in [(False,colors[1],'.'),(True,colors[0],'o')]:
        selected=[e for e in events if (int(e['piece']) in target_set)==is_target]
        ax.scatter([float(e['seconds']) for e in selected],[int(e['piece']) for e in selected],s=6 if not is_target else 12,
                   color=color,marker=marker,alpha=.5,label='高优先级文件涉及的块' if is_target else '其他块')
    ax.set(xlabel='供数端发送切片的时间（秒）',ylabel='真实 piece 索引',title=labels[label]);ax.legend(loc='lower right',frameon=False,fontsize=8)
fig.supxlabel('一个点对应一次实际发送的 16 KiB 切片或尾切片；颜色不代表数据校验状态。',fontsize=9)
save(fig,'piece-slice-order')

summary=dict(total_runs=sum(len(rows) for rows in data.values()),
 successful_runs=sum(r['success'] for rows in data.values() for r in rows),
 failed=[r for rows in data.values() for r in rows if not r['success']],
 download=[dict(variant=k[0],scenario=k[1],**aggregate(rows)) for k,rows in sets(data['download'],['variant','scenario']).items()],
 public=[dict(variant=k[0],**aggregate(rows)) for k,rows in sets(data['public'],['variant']).items()],
 ordinary=unchoke_summary,threads=thread_groups,fastest_thread=fastest_thread['workers'],recommended_thread=recommended_thread['workers'],
 auto_upload_terminal=auto_chosen,auto_upload=aggregate(auto_upload),
 ablations={name:aggregate(data[name]) for name in ['old-four','sync-ablation','explore-ablation']},
 manifests={name:{k:v for k,v in item.items() if k!='files_sha256'} for name,item in manifest.items()},
 representative_changing=representative['tag'])
(root.parent/'研究结果.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'runs':summary['total_runs'],'success':summary['successful_runs'],'thread_recommended':summary['recommended_thread'],
                  'normal_slots':[{k:x[k] for k in ['policy','fastest','recommended']} for x in unchoke_summary]},ensure_ascii=False))
