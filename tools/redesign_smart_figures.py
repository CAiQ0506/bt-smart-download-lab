"""Redraw the measured ttorrent study at its actual A4 print width.

Raw observations remain read-only. Symbols are medians with min/max ranges,
not confidence intervals. Every independent run is also shown where feasible.
"""
import argparse, csv, hashlib, json, math, re, statistics, sys
from pathlib import Path

p=argparse.ArgumentParser()
p.add_argument('--study',type=Path,required=True)
p.add_argument('--output',type=Path,required=True)
p.add_argument('--packages',type=Path)
p.add_argument('--font',type=Path,help='Path to the SimSun/Songti font file')
p.add_argument('--diagrams-only',action='store_true',help='Redraw figures 01 and 02, preserving all measured plots')
a=p.parse_args()
if a.packages:sys.path.insert(0,str(a.packages))
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import patches
from matplotlib.colors import ListedColormap
from matplotlib.font_manager import fontManager
import numpy as np

font_path=a.font or next((q for q in [Path('C:/Windows/Fonts/simsun.ttc'),Path('/mnt/c/Windows/Fonts/simsun.ttc')] if q.is_file()),None)
if font_path is None:raise SystemExit('Provide the Songti font file with --font')
fontManager.addfont(str(font_path))
plt.rcParams.update({'font.family':'SimSun','font.size':10,'axes.titlesize':11,
 'axes.labelsize':10,'xtick.labelsize':9,'ytick.labelsize':9,'legend.fontsize':9,
 'text.color':'black','axes.labelcolor':'black','xtick.color':'black','ytick.color':'black',
 'axes.edgecolor':'black','axes.linewidth':.7,'axes.spines.top':False,
 'axes.spines.right':False,'axes.unicode_minus':False,'pdf.fonttype':42,
 'svg.fonttype':'none','figure.facecolor':'white','savefig.facecolor':'white'})
root=a.study.resolve();out=a.output.resolve();out.mkdir(parents=True,exist_ok=True)
data={n:json.loads((root/n/'results.json').read_text()) for n in
 ['download','old-four','sync-ablation','explore-ablation','threads','unchoke','public']}
manifest={n:json.loads((root/n/'manifest.json').read_text()) for n in data}
C={'old-12':'#8B9BA6','previous':'#947B91','fixed':'#BA874C','intelligent':'#367A72',
 'no-priority':'#8F9799','fifo':'#BA874C','no-explore':'#8F9799','all-sync':'#8F9799'}
N={'old-12':'旧版 12 线程','previous':'原选片策略对照','fixed':'新内核固定 4 线程',
 'intelligent':'在线智能调度','no-priority':'关闭优先级','fifo':'优化前单窗速率',
 'no-explore':'关闭后续探索','all-sync':'同步全部文件'}
records=[];W=16.6/2.54

def save(fig,name,title,description,inputs):
    # Fixed physical dimensions; no tight-bbox rescaling of print typography.
    fig.savefig(out/(name+'.png'),dpi=360,facecolor='white')
    fig.savefig(out/(name+'.pdf'),facecolor='white')
    fig.savefig(out/(name+'.svg'),facecolor='white')
    records.append(dict(id=name,title=title,description=description,
                        width_cm=16.6,height_cm=round(fig.get_figheight()*2.54,2),
                        estimator=('not_applicable' if name[:2] in {'01','02','08','18','19'} else
                          'raw_or_deterministic_transform_as_described' if name[:2] in {'04','07','10','11','13','17'} else 'median'),
                        spread='minimum–maximum where shown; not a confidence interval',
                        inputs=inputs,font='SimSun',dpi=360))
    plt.close(fig)

def grid(ax,axis='x'):
    ax.grid(axis=axis,color='#D9DDE0',lw=.5,ls=':',zorder=0)
    ax.set_axisbelow(True)

def rows(phase,variant=None,scenario=None,regular=None,workers=None):
    return [r for r in data[phase] if (variant is None or r['variant']==variant)
      and (scenario is None or r['scenario']==scenario)
      and (regular is None or r['regular']==str(regular))
      and (workers is None or r['workers']==str(workers))]

def observation(ax,values,y,color,label=None,precision=3):
    x=np.asarray(values,float);m=float(np.median(x))
    ax.plot([x.min(),x.max()],[y,y],color='black',lw=1,zorder=3)
    ax.scatter(x,np.array([y-.10,y,y+.10])[:len(x)],s=17,
               facecolor='white',edgecolor=color,lw=.8,zorder=4)
    ax.scatter([m],[y],s=40,marker='D',color=color,edgecolor='black',lw=.4,zorder=5)
    return m

def box(ax,x,y,w,h,text,fill='#F2F4F3',size=10):
    ax.add_patch(patches.FancyBboxPatch((x,y),w,h,boxstyle='round,pad=0.012,rounding_size=.012',
                 facecolor=fill,edgecolor='black',lw=.7))
    ax.text(x+w/2,y+h/2,text,ha='center',va='center',fontsize=size,color='black',linespacing=1.5)

def arrow(ax,p1,p2,label=None):
    ax.annotate('',xy=p2,xytext=p1,arrowprops=dict(arrowstyle='->',lw=.9,color='black'))
    if label:ax.text((p1[0]+p2[0])/2,(p1[1]+p2[1])/2+.02,label,ha='center',va='bottom',fontsize=9)

# Diagrams use physical millimetres, aligned edges and orthogonal connectors.
# The numerical plots below retain their original helpers and measurements.
def diagram_canvas(height):
    fig,ax=plt.subplots(figsize=(W,height))
    fig.subplots_adjust(0,0,1,1)
    ax.set(xlim=(0,166),ylim=(0,height*25.4));ax.axis('off')
    return fig,ax

def diagram_panel(ax,rect,fill):
    ax.add_patch(patches.FancyBboxPatch(rect[:2],rect[2],rect[3],
        boxstyle='round,pad=0,rounding_size=1.2',facecolor=fill,
        edgecolor='black',lw=.8,zorder=2))

def diagram_text(ax,x,y,text,size=10,weight='normal',ha='center'):
    return ax.text(x,y,text,fontsize=size,fontweight=weight,color='black',
        ha=ha,va='center',zorder=4)

def diagram_path(ax,points,head=True):
    # Only the last straight segment receives a filled arrowhead.
    # No automatic connection style may cut a corner or cross a text box.
    pts=points[:-1] if head else points
    if len(pts)>1:
        ax.plot(*zip(*pts),color='black',lw=.85,solid_capstyle='round',
            solid_joinstyle='round',zorder=3)
    if head:
        ax.add_patch(patches.FancyArrowPatch(points[-2],points[-1],
            arrowstyle='-|>',mutation_scale=9,linewidth=.85,color='black',
            shrinkA=0,shrinkB=0,zorder=3))

# 01: aligned responsibility tiers, with arrows entering the service boundary.
fig,ax=diagram_canvas(3.35)
for rect,fill,title,detail in [
    ((5,66,40,16),'#F8EEE0','输入与会话配置','种子解析 · 文件权重'),
    ((63,66,40,16),'#DDEDE8','SmartPolicy','观测 · 决策 · 所有权'),
    ((121,66,40,16),'#F8EEE0','控制线程','pthread 创建与回收')]:
    diagram_panel(ax,rect,fill)
    cx=rect[0]+rect[2]/2
    diagram_text(ax,cx,76.7,title,10.5,'bold')
    diagram_text(ax,cx,70.4,detail,9.1)
diagram_path(ax,[(47,74),(61,74)])
diagram_path(ax,[(105,74),(119,74)])

diagram_panel(ax,(5,32,156,27),'#F3F5F3')
diagram_text(ax,9,54.8,'Peer 服务执行层',10.5,'bold',ha='left')
for x,title,detail in [(30,'Tracker / Peer 管理','连接　位图　busy'),
        (83,'工作线程轮转','poll / recv / send'),
        (136,'消息与请求调度','编码　解析　在途窗口')]:
    diagram_text(ax,x,45.5,title,10.1,'bold')
    diagram_text(ax,x,37.7,detail,9.2)
diagram_path(ax,[(51.5,44),(61,44)])
diagram_path(ax,[(105,44),(115,44)])
diagram_path(ax,[(83,64.5),(83,60.5)])
diagram_path(ax,[(141,64.5),(141,60.5)])

diagram_panel(ax,(5,6,156,17),'#EAF1F5')
diagram_text(ax,83,19,'缓存与完整性提交',10.5,'bold')
for x,title in [(25,'接收缓存'),(63,'SHA-1 校验'),(102,'跨文件写入'),(141,'位图持久化')]:
    diagram_text(ax,x,11.7,title,9.3)
for x1,x2 in [(39,48),(78,88),(116,126)]:
    diagram_path(ax,[(x1,11.7),(x2,11.7)])
diagram_path(ax,[(83,30.5),(83,24.5)])
diagram_text(ax,83,2,'网络 I/O 在核心锁外；请求、缓存和位图更新在锁内。',8.8)
save(fig,'01-system','智能客户端的模块职责',
    '由当前 C 源码归纳的模块职责；按配置、Peer 服务和完整性提交分层，以正交箭头表示主要推进方向。',
    ['vendor/smart/smart_engine.inc','vendor/smart/smart_policy.c'])

# 02: branch on one horizontal bus, merge before execution, return outside nodes.
fig,ax=diagram_canvas(2.9)
for rect,fill,title,detail1,detail2 in [
    ((13,55,40,15),'#EAF1F5','观测收益','授权：实际发出载荷','线程：新增校验字节'),
    ((69,55,40,15),'#DDEDE8','更新动作估计','Q ← 0.65Q + 0.35r','首次样本直接赋值'),
    ((125,55,36,15),'#F8EEE0','选择下一档位','先补齐未观测动作','再执行 ε-greedy')]:
    diagram_panel(ax,rect,fill);cx=rect[0]+rect[2]/2
    diagram_text(ax,cx,66.4,title,10.3,'bold')
    diagram_text(ax,cx,61.6,detail1,9.1)
    diagram_text(ax,cx,57.2,detail2,9.1)
diagram_path(ax,[(55,62.5),(67,62.5)])
diagram_path(ax,[(111,62.5),(123,62.5)])

diagram_panel(ax,(17,25,61,17),'#DDEDE8')
diagram_panel(ax,(95,25,61,17),'#F8EEE0')
diagram_text(ax,47.5,36.3,'利用　1 - ε = 0.9',10.5,'bold')
diagram_text(ax,47.5,29.9,'在 ≥95% 最佳估计中选最小档位',9.1)
diagram_text(ax,125.5,36.3,'探索　ε = 0.1',10.5,'bold')
diagram_text(ax,125.5,29.9,'随机尝试候选档位',9.1)
diagram_path(ax,[(143,53.5),(143,49),(47.5,49)],head=False)
diagram_path(ax,[(47.5,49),(47.5,43.5)])
diagram_path(ax,[(125.5,49),(125.5,43.5)])

diagram_path(ax,[(47.5,23.5),(47.5,20),(125.5,20),(125.5,23.5)],head=False)
diagram_panel(ax,(62,3,48,11),'#F3F5F3')
diagram_text(ax,86,10.6,'执行选定配置',10,'bold')
diagram_text(ax,86,5.6,'进入下一观测窗口',9)
diagram_path(ax,[(86,20),(86,15.5)])
# Dedicated left gutter: the feedback line never touches or crosses a box.
diagram_path(ax,[(60.5,8.5),(5,8.5),(5,62.5),(11.5,62.5)])
save(fig,'02-learning','探索与利用的反馈闭环',
    '展示当前参数学习器的观测、估计、分支选择、合并执行与反馈；概率为实现参数。',
    ['vendor/smart/smart_policy.c:learn'])

if a.diagrams_only:
    manifest_path=out/'figure-manifest.json'
    existing=json.loads(manifest_path.read_text(encoding='utf-8')) if manifest_path.exists() else []
    container=existing if isinstance(existing,dict) else None
    if container is not None:existing=container['figures']
    replacements={r['id']:r for r in records}
    merged=[replacements.pop(r['id'],r) for r in existing]
    merged.extend(replacements.values())
    if container is not None:container['figures']=merged
    manifest_path.write_text(json.dumps(container if container is not None else merged,ensure_ascii=False,indent=2),encoding='utf-8')
    print('Redrawn diagrams 01 and 02 only; measured plots unchanged.')
    raise SystemExit(0)

# Recompute the exact fixed upload window from immutable raw receiver events.
for r in data['unchoke']:
    amounts=[0]*12
    with (root/'unchoke/trials'/r['tag']/'wire.csv').open() as stream:
        for e in csv.DictReader(stream):
            if e['direction']=='upload' and 0<=float(e['seconds'])<=7.5:amounts[int(e['peer'])]+=int(e['bytes'])
    r['upload_per_peer']=amounts;r['window_rate']=sum(amounts)/1048576/7.5

fig,axes=plt.subplots(1,2,figsize=(W,2.85),layout='constrained',gridspec_kw={'width_ratios':[1.25,1]})
for variant,mark in [('fifo','s'),('fixed','o')]:
    color=C['fifo'] if variant=='fifo' else C['intelligent']
    label=N['fifo'] if variant=='fifo' else '优化后 EWMA 速率'
    xs=[1,2,4,6,8];med=[]
    for k in xs:
        rr=rows('unchoke',variant,regular=k);v=[r['window_rate'] for r in rr];med.append(np.median(v))
        axes[0].scatter([k]*3,v,s=12,color='black',alpha=.45,zorder=3)
    axes[0].plot(xs,med,marker=mark,color=color,lw=1.6,label=label)
    cpu=[np.median([r['cpu_seconds'] for r in rows('unchoke',variant,regular=k)]) for k in xs]
    axes[1].plot(xs,cpu,marker=mark,color=color,lw=1.6)
axes[0].axhline(4,color='black',ls='--',lw=.7);axes[0].text(1.1,4.10,'总发送预算 4 MiB/s',fontsize=8.5)
axes[0].set(xlabel='普通名额 K',ylabel='有效上传吞吐（MiB/s）',xticks=[1,2,4,6,8],ylim=(0,4.45),title='（a）吞吐进入平台')
axes[0].legend(loc='lower right',frameon=False,fontsize=8.5)
axes[1].set(xlabel='普通名额 K',ylabel='原生客户端 CPU 时间（秒）',xticks=[1,2,4,6,8],ylim=(0,20),title='（b）授权过多的代价')
for ax in axes:grid(ax,'y')
save(fig,'03-ordinary','普通授权的吞吐与计算成本','每档三轮；线为中位数，黑点为实测。CPU 时间为多线程累计量；吞吐限定 7.5 秒接收窗口。',['unchoke/results.json','unchoke/trials/*/wire.csv'])

fig,axes=plt.subplots(3,1,figsize=(W,2.9),layout='constrained',sharex=True)
for ax,r in zip(axes,sorted(rows('unchoke',regular='auto'),key=lambda r:r['repeat'])):
    v=np.asarray(json.loads((root/'unchoke/trials'/r['tag']/'grants.json').read_text()),float)
    ax.step(v[:,0],v[:,1],where='post',color=C['intelligent'],lw=1.4)
    ax.set(ylabel=f'第 {r["repeat"]} 轮 K',yticks=[1,4,6,8],ylim=(.5,8.6),xlim=(0,7.5))
    ax.text(7.4,2,'末值 '+str(int(v[-1,1])),ha='right',fontsize=9);grid(ax,'x')
axes[-1].set_xlabel('客户端调度起点后的时间（秒）')
save(fig,'04-auto-slots','三轮普通名额在线轨迹','逐轮分面，保留原始阶梯与重叠轨迹，不对学习过程平滑。',['unchoke/trials/*/grants.json'])

fig,ax=plt.subplots(figsize=(W,3.1),layout='constrained')
capacity=np.array([.2,.3,.45,.7,1,1.3,1.6,1.8,2,2.3,2.5,2.8]);yy=np.arange(12)
for variant,shift,mark in [('fifo',-.14,'s'),('fixed',.14,'o')]:
    rates=np.asarray([r['upload_per_peer'] for r in rows('unchoke',variant,regular=6)])/1048576/7.5
    med=np.median(rates,axis=0);lo=med-rates.min(axis=0);hi=rates.max(axis=0)-med
    ax.errorbar(med,yy+shift,xerr=[lo,hi],fmt=mark,ms=3.5,color=C['fifo'] if variant=='fifo' else C['intelligent'],lw=.7,capsize=2,label=N['fifo'] if variant=='fifo' else '优化后 EWMA 速率')
ax.scatter(capacity,yy,marker='|',s=90,color='black',lw=1,label='接收端设定容量')
ax.set(yticks=yy,yticklabels=[f'Peer {i:02d}' for i in yy],xlabel='接收端有效速率（MiB/s）',xlim=(0,3.1))
ax.invert_yaxis();grid(ax)
ax.legend(loc='upper center',bbox_to_anchor=(.5,-.14),ncol=3,frameon=False,fontsize=8.5)
save(fig,'05-allocation','不同接收端获得的上传速率','K=6，另一个固定探索名额；符号为三轮中位数，横线为最小到最大值，竖线为容量设定。',['unchoke/trials/*/wire.csv','tools/smart_benchmark.py'])

fig,axes=plt.subplots(1,2,figsize=(W,2.9),layout='constrained')
xs=[1,2,4,8,12,16]
for ax,key,label,col in [(axes[0],'seconds','完整下载耗时（秒）',C['fixed']), (axes[1],'peak_rss_mib','峰值 RSS（MiB）',C['intelligent'])]:
    med=[];low=[];high=[]
    for n in xs:
        v=[r[key] for r in rows('threads',workers=n)];m=np.median(v);med.append(m);low.append(m-min(v));high.append(max(v)-m)
        ax.scatter([n]*3,v,s=12,color='black',alpha=.45,zorder=3)
    ax.errorbar(xs,med,yerr=[low,high],color=col,marker='o',lw=1.3,capsize=3,ms=4)
    ax.set(xlabel='实际工作线程数 T',ylabel=label,xticks=xs);grid(ax,'y')
axes[0].set_title('（a）局部尺度比较小幅差异');axes[1].set(title='（b）增加线程的内存成本',ylim=(0,14))
save(fig,'06-threads','线程数量与耗时及内存','同一新内核、异速来源；每档三轮，点为中位数，误差线为范围。左轴为局部尺度，右轴从零开始。',['threads/results.json'])

rr=rows('download','intelligent','changing');chosen=sorted(rr,key=lambda r:r['seconds'])[1]
states=np.asarray(json.loads((root/'download/trials'/chosen['tag']/'states.json').read_text()),float)
fig,axes=plt.subplots(3,1,figsize=(W,3.8),layout='constrained',sharex=True,gridspec_kw={'height_ratios':[1,1.25,1]})
axes[0].step(states[:,0],states[:,1],where='post',color=C['fixed'],lw=1.3);axes[0].set(ylabel='工作线程 T',yticks=[1,4,8,12,16])
axes[1].plot(states[:,0],states[:,4]/1048576,color=C['intelligent'],lw=.85);axes[1].set(ylabel='接收速率\n（MiB/s）',ylim=(0,None))
axes[2].step(states[:,0],states[:,6]/161*100,where='post',color=C['intelligent'],lw=1.2);axes[2].set(ylabel='校验完成（%）',yticks=[0,50,100],ylim=(0,105),xlabel='调度起点后的时间（秒）')
for ax in axes:ax.axvline(2,color='black',ls='--',lw=.7);grid(ax)
axes[0].text(2.05,3,'两组 Peer 交换快慢',fontsize=8.5)
save(fig,'07-online','动态线程 接收速率与校验进度','选择全量耗时居中的一轮；接收速率为约 0.1 秒原始窗口，未平滑；三条纵轴分别标明单位。',[f'download/trials/{chosen["tag"]}/states.json'])

total=manifest['download']['bytes'];start=sum(x['bytes'] for x in manifest['download']['files_sha256'][:-1]);first=start//262144
fig,ax=plt.subplots(figsize=(W,2.65));fig.subplots_adjust(0,0,1,1);ax.set(xlim=(0,1),ylim=(0,1));ax.axis('off')
ax.text(.015,.91,'真实字节区间的优先级映射',fontsize=11)
box(ax,.03,.64,.42,.17,f'file-078.bin\n权重 1；长度 524027 B',fill='#EAF1F5',size=9.5)
box(ax,.48,.64,.49,.17,f'file-079.bin\n权重 7；长度 524977 B',fill='#F8EEE0',size=9.5)
for i,piece in enumerate(range(first-1,161)):
    x=.03+i*.193
    target=(piece>=first);weight=7 if target else 1
    box(ax,x,.32,.175,.19,f'piece {piece}\n映射权重 {weight}',fill='#F8EEE0' if target else '#EAF1F5',size=9.5)
    arrow(ax,(x+.087,.64),(x+.087,.51))
ax.text(.03,.18,f'piece {first} 跨文件边界：只有实际重叠才继承权重 7。',fontsize=9.5)
ax.text(.03,.065,'常规 piece：16 × 16 KiB；末块 piece 160：113 B，只有 1 个尾切片。',fontsize=9.5)
save(fig,'08-priority-map','跨文件块与尾切片的映射','结构示意，框宽不表示字节长度；数值与块索引来自 80 文件构造种子。',['download/manifest.json','tools/smart_benchmark.py:fixture'])

variants=['old-12','previous','fixed','intelligent','no-priority']
fig,axes=plt.subplots(1,2,figsize=(W,2.9),layout='constrained',sharey=True)
for ax,scenario,title in zip(axes,['uniform','heterogeneous'],['（a）供数速度一致','（b）供数速度不同']):
    for i,v in enumerate(variants):
        vals=[r['target_s'] for r in rows('download',v,scenario)];m=observation(ax,vals,i,C[v])
        ax.text(m+.12,i+.18,f'{m:.3f}',fontsize=8.5)
    ax.set(title=title,xlabel='目标文件相关块完成时间（秒）',xlim=(0,8.1),yticks=range(5),yticklabels=[N[v] for v in variants]);grid(ax)
axes[0].invert_yaxis()
save(fig,'09-priority-target','高优先级文件更早可用','目标为 file-079.bin；钻石为三轮中位数，空心点为原始观测，横线为最小到最大值。',['download/results.json'])

fig,axes=plt.subplots(2,1,figsize=(W,3.75),layout='constrained',sharex=True)
for ax,v in zip(axes,['old-12','intelligent']):
    r=sorted(rows('download',v,'uniform'),key=lambda r:r['seconds'])[1]
    ev=list(csv.DictReader((root/'download/trials'/r['tag']/'wire.csv').open()))
    for is_target,color,mark in [(False,C['old-12'],'.'),(True,C['fixed'],'o')]:
        es=[e for e in ev if (int(e['piece'])>=first)==is_target]
        ax.scatter([float(e['seconds']) for e in es],[int(e['piece']) for e in es],s=5 if not is_target else 11,
                   color=color,marker=mark,alpha=.65,label='目标文件相关块' if is_target else '其他块')
    ax.set(ylabel='piece 索引',yticks=[0,40,80,120,160],ylim=(-5,167));ax.text(.02,.78,N[v],transform=ax.transAxes,fontsize=10)
    ax.legend(loc='lower right',frameon=False,fontsize=8.5);grid(ax)
axes[-1].set_xlabel('供数端实际发送切片的时间（秒）')
save(fig,'10-request-order','真实切片发送轨迹','两种实现分别选全量耗时居中的一轮；每点为一个切片或尾切片；供数端发送时间不同于本机校验时间。',['download/trials/*/wire.csv'])

def commits(r):
    result={}
    for t,piece,_ in re.findall(r'^SMART_COMMIT ([0-9.]+) (\d+) (\d+)',(root/'download/trials'/r['tag']/'client.log').read_text(errors='replace'),re.M):
        result[int(piece)]=float(t)
    return result

fig,ax=plt.subplots(figsize=(W,2.75),layout='constrained')
file_completion=[]
for v,ls in [('fixed','--'),('intelligent','-'),('no-priority',':')]:
    r=sorted(rows('download',v,'uniform'),key=lambda r:r['seconds'])[1];ct=commits(r);elapsed=[];pos=0
    for f in manifest['download']['files_sha256']:
        end=pos+f['bytes'];elapsed.append(max(ct[j] for j in range(pos//262144,(end-1)//262144+1)));pos=end
    x=sorted(elapsed);ax.step([0]+x,[0]+list(range(1,81)),where='post',ls=ls,color=C[v],lw=1.6,label=N[v])
    file_completion.append(dict(variant=v,tag=r['tag'],completion_seconds=elapsed))
ax.set(xlabel='调度起点后的时间（秒）',ylabel='相关块全部校验的文件数',ylim=(0,83),yticks=[0,20,40,60,80]);grid(ax)
ax.legend(loc='lower right',frameon=False)
save(fig,'11-file-completion','完整文件可用数量随时间变化','各方法选全量耗时居中的单轮，利用 SMART_COMMIT 与真实文件边界重建；不是三轮均值，也不是刷新的 GUI 进度。',['download/trials/*/client.log','download/manifest.json'])
(out/'file-completion-data.json').write_text(json.dumps(file_completion,indent=2),encoding='utf-8')

fig,axes=plt.subplots(3,1,figsize=(W,4.25),layout='constrained',sharex=True)
for ax,sc,title in zip(axes,['uniform','heterogeneous','changing'],['（a）一致供数','（b）异速来源','（c）下载中交换快慢']):
    for i,v in enumerate(variants):
        vals=[r['seconds'] for r in rows('download',v,sc)];m=observation(ax,vals,i,C[v]);ax.text(m+.10,i+.04,f'{m:.3f}',fontsize=8.5,va='bottom')
    ax.set(yticks=range(5),yticklabels=[N[v] for v in variants],xlim=(0,8.15));ax.invert_yaxis();grid(ax);ax.text(.02,.90,title,transform=ax.transAxes,fontsize=10,bbox=dict(facecolor='white',edgecolor='none',pad=1))
axes[-1].set_xlabel('完整下载耗时（秒）；三轮中位数与全部原始点')
save(fig,'12-main-scenarios','三个供数场景的全量耗时','使用共用横轴比较全部方法；每档 n=3，钻石为中位数，线为范围；离场失败单独作图。',['download/results.json'])

selected=[r for v in variants for r in sorted(rows('download',v,'rare-leave'),key=lambda r:r['repeat'])]
matrix=np.zeros((len(selected),161))
for i,r in enumerate(selected):
    text=(root/'download/trials'/r['tag']/'client.log').read_text(errors='replace')
    for j in set(map(int,re.findall(r'^BT_VERIFIED (\d+)',text,re.M))):matrix[i,j]=1
assert all(int(matrix[i].sum())==r['verified_pieces'] for i,r in enumerate(selected))
fig,ax=plt.subplots(figsize=(W,3.75),layout='constrained')
ax.imshow(matrix,aspect='auto',interpolation='nearest',cmap=ListedColormap(['#E4E8EB','#4C8D82']),vmin=0,vmax=1,extent=(-.5,160.5,14.5,-.5))
ax.set(yticks=np.arange(15),yticklabels=[f'{N[r["variant"]]}  {r["repeat"]}' for r in selected],xticks=[0,40,80,107,120,160],xlabel='真实 SHA-1 校验块索引')
ax.axvspan(106.5,110.5,facecolor='none',edgecolor='black',lw=.9)
for y in np.arange(.5,14.5):ax.axhline(y,color='white',lw=.4)
for y in [2.5,5.5,8.5,11.5]:ax.axhline(y,color='white',lw=2)
ax.set_xlim(-.5,181)
for i,r in enumerate(selected):ax.text(163,i,f'{r["verified_pieces"]}/161',fontsize=8.5,va='center')
ax.set_title('每行一轮；色块表示通过校验，浅灰表示未完成',fontsize=10)
save(fig,'13-rare-exit','稀缺来源离场后的最终位图','107—110 号块只由 Peer 0 提供；其 4 秒后停止供数。旧版三轮缺四块，其余对照完成；矩阵直接取 BT_VERIFIED 事件。',['download/trials/*/client.log','tools/smart_benchmark.py:rare'])

fig,axes=plt.subplots(1,3,figsize=(W,2.65),layout='constrained')
cases=[('只改变同步范围','完整耗时（秒）',data['sync-ablation'],rows('download','fixed','heterogeneous'),'seconds',['全部文件','新增覆盖文件']),
 ('只关闭后续探索','完整耗时（秒）',data['explore-ablation'],rows('download','intelligent','changing'),'seconds',['关闭探索','在线控制']),
 ('只关闭文件优先级','目标文件时间（秒）',rows('download','no-priority','uniform'),rows('download','intelligent','uniform'),'target_s',['关闭优先级','三级优先级'])]
for ax,(title,label,left,right,key,cats) in zip(axes,cases):
    for i,rr,col in [(0,left,C['old-12']),(1,right,C['intelligent'])]:
        vals=np.array([r[key] for r in rr]);m=np.median(vals)
        ax.bar(i,m,width=.52,color=col,edgecolor='black',lw=.5,hatch='//' if i else None,zorder=2)
        ax.scatter(i+np.array([-.08,0,.08]),vals,s=12,color='black',zorder=4)
        ax.text(i,max(vals)+.12,f'{m:.3f}',ha='center',fontsize=9)
    ax.set(title=title,ylabel=label,xticks=[0,1],xticklabels=cats,ylim=(0,8));ax.tick_params(axis='x',labelsize=8.5);grid(ax,'y')
save(fig,'14-ablation','单项消融与作用归因','柱为三轮中位数，点为每轮观测；前两图的全量耗时与第三图的目标时间分别比较，不能相加归因。',['sync-ablation/results.json','explore-ablation/results.json','download/results.json'])

fig,axes=plt.subplots(1,2,figsize=(W,2.6),layout='constrained',sharey=True)
for ax,key,title in zip(axes,['seconds','target_s'],['（a）397 文件全部完成','（b）列表末尾目标文件']):
    for i,v in enumerate(['old-12','fixed','intelligent']):
        m=observation(ax,[r[key] for r in rows('public',v)],i,C[v]);ax.text(m+.55,i+.08,f'{m:.3f}',fontsize=9)
    ax.set(yticks=range(3),yticklabels=[N[v] for v in ['old-12','fixed','intelligent']],xlabel='完成时间（秒）',xlim=(0,44),title=title);grid(ax)
axes[0].invert_yaxis()
save(fig,'15-public','公开多文件种子的完整性能比较','同一原种子 info 字典，固定 16 个本机 TCP Peer，每种实现三轮，钻石为中位数，空心点为原始轮次。',['public/results.json'])

fig,axes=plt.subplots(1,2,figsize=(W,2.5),layout='constrained',sharey=True)
for ax,key,label,limit in [(axes[0],'cpu_seconds','原生客户端 CPU 时间（秒）',4.8),(axes[1],'peak_rss_mib','峰值 RSS（MiB）',21)]:
    for i,v in enumerate(['old-12','fixed','intelligent']):
        vals=[r[key] for r in rows('public',v)];m=observation(ax,vals,i,C[v]);ax.text(m+limit*.025,i+.12,f'{m:.2f}',fontsize=9)
    ax.set(yticks=range(3),yticklabels=[N[v] for v in ['old-12','fixed','intelligent']],xlabel=label,xlim=(0,limit));grid(ax)
axes[0].invert_yaxis()
save(fig,'16-resources','397 文件下载的资源开销','仅计原生 C 客户端进程；两图均从零开始。CPU 为累积秒数，RSS 为每轮峰值，误差线为最小到最大值。',['public/results.json'])

sizes=np.array([r['bytes'] for r in manifest['public']['files_sha256']]);positive=np.sort(sizes[sizes>0])
fig,axes=plt.subplots(1,2,figsize=(W,2.6),layout='constrained')
axes[0].step(positive/1024,np.arange(1,len(positive)+1)/len(positive)*100,where='post',color=C['intelligent'],lw=1.5)
axes[0].set(xscale='log',xlabel='单文件长度（KiB，对数轴）',ylabel='非空文件的累计比例（%）',ylim=(0,105),title='（a）文件长度不均匀')
axes[0].set_xticks([.01,1,100,10000],labels=['0.01','1','100','10000'])
axes[0].xaxis.set_minor_locator(matplotlib.ticker.NullLocator())
axes[0].text(.04,.83,f'共 397 文件\n含 {sum(sizes==0)} 个空文件',transform=axes[0].transAxes,fontsize=9)
large=np.sort(sizes)[::-1];cum=np.cumsum(large)/sum(large)*100
axes[1].plot(np.arange(1,398),cum,color=C['fixed'],lw=1.5)
axes[1].set(xlabel='按大小降序的前 N 个文件',ylabel='覆盖总字节数（%）',ylim=(0,105),xlim=(0,397),title='（b）字节量集中程度')
for ax in axes:grid(ax)
save(fig,'17-dataset','397 文件的数据分布','左图对非空文件计算累计比例，空文件单独标明。右图按大小降序统计，不代表实际下载顺序。',['public/manifest.json:files_sha256'])

fig,ax=plt.subplots(figsize=(W,2.9));fig.subplots_adjust(0,0,1,1);ax.set(xlim=(0,1),ylim=(0,1));ax.axis('off')
texts=['领取块所有权\n预留到唯一 Peer','按偏移请求切片\n尾切片取真实长度','收齐并核验 SHA-1\n失败则释放重试',
 '提交临时位图\n同步后原子替换','同步新增覆盖文件\nfdatasync','跨文件写入\npwrite 显式偏移']
positions=[(.03,.62),(.375,.62),(.72,.62),(.03,.13),(.375,.13),(.72,.13)]
for i,((x,y),text) in enumerate(zip(positions,texts)):box(ax,x,y,.25,.24,text,fill='#DDEDE8' if i in [2,3] else '#F2F4F3',size=9.5)
arrow(ax,(.28,.74),(.375,.74));arrow(ax,(.625,.74),(.72,.74));arrow(ax,(.845,.62),(.845,.37))
arrow(ax,(.72,.25),(.625,.25));arrow(ax,(.375,.25),(.28,.25))
ax.text(.02,.47,'校验与写入完成事件用于性能观测；持久化位图在文件同步之后提交。',fontsize=9)
save(fig,'18-integrity','接收 校验与断点提交顺序','按当前实现归纳的状态流程；失败恢复重做必要请求，不将接收字节提前标为可靠完成。',['vendor/smart/data.c','vendor/smart/parallel.c:checkpoint_bitmap'])

fig,ax=plt.subplots(figsize=(W,2.05));fig.subplots_adjust(0,0,1,1);ax.set(xlim=(0,1),ylim=(0,1));ax.axis('off')
box(ax,.02,.68,.25,.25,'HTTP Tracker\n返回 compact 地址',size=9.5)
box(ax,.38,.68,.25,.25,'原生 C 客户端\n固定版与在线版',fill='#F8EEE0',size=9.5)
box(ax,.74,.68,.24,.25,'Ubuntu ext4\n全新输出目录',fill='#EAF1F5',size=9.5)
arrow(ax,(.27,.80),(.38,.80));arrow(ax,(.63,.80),(.74,.80))
box(ax,.02,.10,.25,.28,'已核验源数据\n80 或 397 个文件',fill='#EAF1F5',size=9.5)
box(ax,.38,.10,.25,.28,'本机 TCP Peer\n12 或 16 个来源',fill='#DDEDE8',size=9.5)
box(ax,.74,.10,.24,.28,'独立观察与核验\nCPU · RSS · 内容',size=9.5)
arrow(ax,(.27,.24),(.38,.24));arrow(ax,(.50,.38),(.50,.68))
ax.text(.54,.51,'真实 BT\n请求与响应',fontsize=9,va='center')
arrow(ax,(.86,.68),(.86,.38))
save(fig,'19-topology','可控实验的真实协议路径','Tracker 和供数端由测试工具启动；下载由原生客户端执行；网络为本机 TCP 回环，未用动画刷新代替协议传输。',['tools/smart_benchmark.py'])

provenance=dict(raw_source=str(root),total_runs=sum(map(len,data.values())),raw_sources_sha256={},figures=records,
  rules=['Raw JSON and protocol logs not modified','Fixed 7.5-second upload receiver window',
         'n=3 independent runs per condition; no significance claims','Median and min–max ranges; all observations retained',
         'Representative trace chosen by median end-to-end completion time','No smoothing','A4 print width 16.6 cm'])
for phase in data:
    q=root/phase/'results.json';provenance['raw_sources_sha256'][str(q)]=hashlib.sha256(q.read_bytes()).hexdigest()
(out/'figure-manifest.json').write_text(json.dumps(provenance,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'figures':len(records),'output':str(out),'runs':provenance['total_runs']},ensure_ascii=False))
