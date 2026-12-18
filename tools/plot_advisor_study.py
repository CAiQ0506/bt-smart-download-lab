"""Songti, black labels, measured points and explicit min/max ranges."""
import argparse,csv,hashlib,json,math,statistics,sys,unicodedata
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--packages',type=Path)
p.add_argument('--font',type=Path);p.add_argument('--output',type=Path,default=ROOT/'results'/'figures'/'advisor')
a=p.parse_args()
if a.packages:sys.path.insert(0,str(a.packages))
sys.path.insert(0,str(ROOT))
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.font_manager import fontManager
from matplotlib import patches
from matplotlib.ticker import FuncFormatter
import numpy as np
from experiments.summarize import summarize
DATA=ROOT/'experiments'/'data';S=summarize(DATA);OUT=a.output;OUT.mkdir(exist_ok=True,parents=True)
font=a.font or next((v for v in [Path('C:/Windows/Fonts/simsun.ttc'),Path('/mnt/c/Windows/Fonts/simsun.ttc')] if v.is_file()),None)
if font is None:raise SystemExit('Provide the Songti font file with --font')
fontManager.addfont(str(font))
STYLE={'font.family':'SimSun','font.size':10,'axes.labelsize':10,'axes.titlesize':11,
 'xtick.labelsize':9,'ytick.labelsize':9,'legend.fontsize':9,'text.color':'black',
 'axes.labelcolor':'black','xtick.color':'black','ytick.color':'black','axes.edgecolor':'black',
 'axes.linewidth':.7,'axes.spines.top':False,'axes.spines.right':False,'axes.unicode_minus':False,
 'pdf.fonttype':42,'svg.fonttype':'none','savefig.facecolor':'white','figure.facecolor':'white'}
C=['#8C939D','#BD8B54','#397D72','#A7808E'];records=[]
def save(fig,name,title,note):
    for ext in ['png','pdf','svg']:fig.savefig(OUT/(name+'.'+ext),dpi=400,facecolor='white')
    records.append({'id':name,'title':title,'note':note,'font':'SimSun','dpi':400,
        'width_cm':fig.get_figwidth()*2.54,'height_cm':fig.get_figheight()*2.54})
    plt.close(fig)
def grid(ax):ax.grid(axis='y',color='#D7DBDE',lw=.5,ls=':');ax.set_axisbelow(True)
def foot(fig,text,fontsize=9):
    lines=[];line='';length=0
    for character in text:
        width=2 if unicodedata.east_asian_width(character) in 'WF' else 1
        if length+width>100:lines.append(line);line='';length=0
        line+=character;length+=width
    if line:lines.append(line)
    fig.supxlabel('\n'.join(lines),fontsize=fontsize)
def raw_bars(ax,rr,labels,colors=C):
    for i,r in enumerate(rr):
        if r is None:continue
        m=r['median'];v=r['raw']
        if m is None:continue
        ax.bar(i,m,color=colors[i],edgecolor='black',lw=.6,width=.58)
        ax.errorbar([i],[m],yerr=[[m-min(v)],[max(v)-m]],fmt='none',ecolor='black',capsize=3,lw=.8)
        ax.scatter(np.linspace(i-.08,i+.08,len(v)),v,s=13,facecolor='white',edgecolor='black',lw=.6,zorder=4)
        ax.annotate(f'{m:.2f}',(i,max(v)),xytext=(0,6),textcoords='offset points',ha='center',fontsize=8.5)
    ax.set_xticks(range(len(labels)),labels);ax.set_xlim(-.6,len(labels)-.4);ax.set_ylim(bottom=0);grid(ax)

with plt.rc_context(STYLE):
    fig,axes=plt.subplots(2,3,figsize=(6.55,4.9),layout='constrained',sharex=True,sharey=True)
    image=None
    for row,scenario in enumerate(['upload','changing']):
        for col,t in enumerate([1,4,8]):
            ax=axes[row,col];matrix=np.array([[next(r['median'] for r in S['joint']
                if r['scenario']==scenario and r['T']==t and r['K']==k and r['O']==o) for k in [3,4,6]] for o in [0,1,2]])
            image=ax.imshow(matrix,cmap='YlGnBu',vmin=0,vmax=4,aspect='auto',alpha=.55)
            for y in range(3):
                for x in range(3):ax.text(x,y,f'{matrix[y,x]:.3f}',ha='center',va='center',color='black',fontsize=9.5)
            ax.set(xticks=range(3),xticklabels=[3,4,6],yticks=range(3),yticklabels=[0,1,2],
                   xlabel='普通槽 K',ylabel='乐观槽 O' if col==0 else '',
                   title=('容量固定' if row==0 else '中途变化')+f'　T={t}')
            ax.spines[['top','right']].set_visible(True)
    bar=fig.colorbar(image,ax=axes.ravel().tolist(),shrink=.75,pad=.02);bar.set_label('有效上传吞吐（MiB/s）')
    foot(fig,'162 轮原生 TCP 测量；每格 3 轮中位数；各面板共用 0 至 4 MiB/s 色标。')
    save(fig,'05-线程与槽位联合扫描','线程与普通槽 乐观槽的联合扫描','固定 6 秒接收窗，未按单个面板改变色标。')

    fig,axes=plt.subplots(1,2,figsize=(6.55,3.55),layout='constrained',sharey=True)
    for ax,scenario in zip(axes,['upload','changing']):
        for k,o,color,marker,label in [(3,1,C[0],'s','3+1（总计 4）'),(4,1,C[1],'o','4+1（总计 5）'),(6,1,C[2],'^','6+1（总计 7）')]:
            rr=[next(r for r in S['joint'] if r['scenario']==scenario and r['T']==t and r['K']==k and r['O']==o) for t in [1,4,8]]
            ax.errorbar([1,4,8],[r['median'] for r in rr],yerr=[[r['median']-r['minimum'] for r in rr],[r['maximum']-r['median'] for r in rr]],
                fmt=marker+'-',color=color,capsize=3,ms=4,lw=1.3,label=label)
        ax.set(title='容量固定' if scenario=='upload' else '中途交换容量',xlabel='工作线程 T',xticks=[1,4,8],ylim=(0,4.4));grid(ax)
    axes[0].set_ylabel('有效上传吞吐（MiB/s）');axes[0].legend(loc='lower right',frameon=False,fontsize=8)
    foot(fig,'同一 O=1，检查单线程变多线程后 K 是否需要同步改变。误差线为三轮范围。')
    save(fig,'06-四加一与单多线程','固定乐观槽时普通槽与线程的相互作用','图中总名额口径明确区分。')

    fig,axes=plt.subplots(1,2,figsize=(6.55,3.6),layout='constrained')
    for scenario,color,marker,label in [('upload',C[1],'s','容量固定'),('changing',C[2],'o','中途交换容量')]:
        rr=[next(r for r in S['joint'] if r['scenario']==scenario and r['T']==4 and r['K']==4 and r['O']==o) for o in [0,1,2]]
        axes[0].errorbar([0,1,2],[r['median'] for r in rr],yerr=[[r['median']-r['minimum'] for r in rr],[r['maximum']-r['median'] for r in rr]],
                        fmt=marker+'-',color=color,capsize=3,ms=4,lw=1.3,label=label)
        axes[1].plot([0,1,2],[r['served_peers'] for r in rr],marker=marker,color=color,lw=1.3,ms=4,label=label)
    axes[0].set(title='（a）乐观探索的吞吐效果',ylabel='有效上传吞吐（MiB/s）',ylim=(0,4.4))
    axes[1].set(title='（b）乐观探索的服务覆盖',ylabel='收到有效载荷的 Peer 数',ylim=(0,13))
    for ax in axes:ax.set(xlabel='乐观槽 O',xticks=[0,1,2]);grid(ax);ax.legend(loc='lower right',frameon=False,fontsize=8)
    foot(fig,'固定 T=4、K=4；吞吐和覆盖是不同目标。未服务到的 Peer 不按零秒延迟处理。')
    save(fig,'07-乐观槽吞吐与服务覆盖','乐观槽的吞吐与服务覆盖权衡','点为三轮中位数；覆盖最大值为 12。')

    if 'download_seconds' in S:
        fig,axes=plt.subplots(1,2,figsize=(6.55,3.55),layout='constrained')
        for scenario,color,marker,label in zip(['uniform','heterogeneous','changing'],C,['s','o','^'],['同速来源','异速来源','中途交换快慢']):
            rr=sorted([r for r in S['download_seconds'] if r['scenario']==scenario],key=lambda r:r['T'])
            xs=[r['T'] for r in rr];ys=[r['median'] for r in rr]
            axes[0].errorbar(xs,ys,yerr=[[r['median']-r['minimum'] for r in rr],[r['maximum']-r['median'] for r in rr]],fmt=marker+'-',color=color,lw=1.2,capsize=2,ms=3,label=label)
            speed=[next(r['median'] for r in S['download'] if r['scenario']==scenario and r['T']==t) for t in xs]
            axes[1].plot(xs,[v/speed[0]*100 for v in speed],marker=marker,color=color,lw=1.2,ms=3,label=label)
        axes[0].set(title='（a）完整耗时的实际量级',ylabel='完整下载耗时（秒）',ylim=(0,None));axes[0].legend(frameon=False,loc='lower right',fontsize=8)
        axes[1].axhline(100,color='black',ls='--',lw=.7);axes[1].set(title='（b）以各自单线程为 100%',ylabel='相对单线程吞吐（%）')
        for ax in axes:ax.set(xlabel='工作线程 T',xticks=[1,2,4,8,12,16]);grid(ax)
        foot(fig,'同一内核、同一载荷、三种供数条件，每档 3 轮；百分比面板单独标明归一化。')
        save(fig,'08-不同条件下的最佳线程','不同供数条件下的下载线程扫描','左轴从零起始，右图揭示小幅差异而不隐藏实际量级。')

    if 'course' in S:
        fig,axes=plt.subplots(1,2,figsize=(6.55,3.6),layout='constrained')
        old=sorted(S['course'],key=lambda r:r['T'])
        new=next(r for r in S['download_seconds'] if r['scenario']=='uniform' and r['T']==1)
        raw_bars(axes[0],old+[new],['课程\n1 线程','课程\n4 线程','课程\n12 线程','新内核\n1 线程']);axes[0].set_ylabel('完整下载耗时（秒）')
        for variant,rows,color,marker,label in [('course',old,C[0],'s','课程旧内核'),('new',[r for r in S['download_seconds'] if r['scenario']=='uniform'],C[2],'o','连接与线程解耦内核')]:
            rows=sorted(rows,key=lambda r:r['T']);axes[1].plot([r['T'] for r in rows],[r['cpu_seconds'] for r in rows],marker=marker,color=color,label=label,lw=1.3)
        axes[1].set(xlabel='工作线程 T',ylabel='累计 CPU 时间（秒）',ylim=(0,None),xticks=[1,4,8,12,16]);axes[1].legend(loc='upper left',frameon=False,fontsize=8);grid(axes[1])
        foot(fig,'重新运行课程基础单线程基线；原始结果和失败均保留。')
        save(fig,'09-课程基础单线程补测','课程基础版与新内核的直接比较','同一 80 文件同速来源，所有耗时按完整落盘口径。')

    if (ROOT/'models'/'download.json').is_file():
        fig,axes=plt.subplots(1,2,figsize=(6.55,3.5),layout='constrained')
        for ax,role in zip(axes,['download','upload']):
            data=json.loads((ROOT/'models'/(role+'-learning.json')).read_text(encoding='utf-8'))[0]['history']
            ax.plot([r['epoch'] for r in data],[r['train_mse'] for r in data],color=C[1],label='训练轮次 1')
            ax.plot([r['epoch'] for r in data],[r['validation_mse'] for r in data],color=C[2],ls='--',label='验证轮次 2')
            ax.set(title='下载模型' if role=='download' else '上传模型',xlabel='Adam 训练轮数',ylabel='标准化均方误差（对数轴）',yscale='log');grid(ax);ax.legend(loc='upper right',frameon=False,fontsize=8)
            ax.yaxis.set_major_formatter(FuncFormatter(lambda value,position:f'{value:.0e}'))
        foot(fig,'固定展示集成中 seed=17 的训练过程；验证选择轮数，完整第 3 轮不参与选择。')
        save(fig,'10-神经网络真实训练曲线','神经网络训练与验证误差','曲线不是客户端测速，不把训练损失称作下载性能。')
        fig,axes=plt.subplots(1,2,figsize=(6.55,3.55),layout='constrained')
        for ax,role in zip(axes,['download','upload']):
            model=json.loads((ROOT/'models'/(role+'.json')).read_text(encoding='utf-8'));test=model['test']
            hi=max(test['observed']+test['predictions'])*1.12
            ax.plot([0,hi],[0,hi],ls='--',color='black',lw=.8,label='预测等于实测')
            ax.scatter(test['observed'],test['predictions'],s=20,facecolor=C[2],edgecolor='black',lw=.4)
            ax.set(xlim=(0,hi),ylim=(0,hi),xlabel='独立测试实测（MiB/s）',ylabel='模型预测（MiB/s）',title='下载模型' if role=='download' else '上传模型')
            ax.text(.96,.05,f'n={test["n"]}\nMAE={test["mae_mib_s"]:.3f} MiB/s',transform=ax.transAxes,ha='right',va='bottom',fontsize=9);grid(ax)
        foot(fig,'独立完整试验的第 3 次重复；只检验已知场景和已见档位，不能推断公网泛化。')
        save(fig,'11-独立测试预测误差','神经网络独立测试的预测误差','测试数据未用于训练、归一化或训练轮数选择。')

    if 'evaluation' in S:
        policies=['fixed-4+1','epsilon','deep-fixed','deep-hybrid'];labels=['固定\n4+1','原在线\n策略','模型\n固定','模型\n混合']
        fig,axes=plt.subplots(1,3,figsize=(6.55,3.65),layout='constrained',sharey=True)
        for ax,scenario,title in zip(axes,['uniform','heterogeneous','changing'],['同速来源','异速来源','中途交换快慢']):
            rr=[next(r for r in S['evaluation_seconds'] if r['role']=='download' and r['scenario']==scenario and r['policy']==policy) for policy in policies]
            raw_bars(ax,rr,labels);ax.set_title(title);ax.tick_params(axis='x',labelsize=8);ax.margins(y=.18)
        axes[0].set_ylabel('完整下载耗时（秒）')
        foot(fig,'原在线为 ε-greedy；模型混合保留在线反馈。每组 3 轮，图为原生传输计时。')
        save(fig,'12-深度学习下载独立复测','训练后独立下载对照','同一组新运行，不与过去不同时间运行的数据混算模型提升。')
        fig,axes=plt.subplots(1,2,figsize=(6.55,3.65),layout='constrained',sharey=True)
        for ax,scenario,title in zip(axes,['upload','changing'],['容量固定','中途交换容量']):
            rr=[next(r for r in S['evaluation'] if r['role']=='upload' and r['scenario']==scenario and r['policy']==policy) for policy in policies]
            raw_bars(ax,rr,labels);ax.set_title(title);ax.set_ylim(0,4.4)
        axes[0].set_ylabel('有效上传吞吐（MiB/s）')
        foot(fig,'每轮固定 6 秒接收窗，总发送预算 4 MiB/s；模型预测值不计入图中实测。')
        save(fig,'13-深度学习上传独立复测','训练后独立上传对照','模型混合版固定预测线程数，使用真实上传收益更新普通槽。')

(OUT/'figure-manifest.json').write_text(json.dumps({'figures':records,'source_summary':S['parts']},ensure_ascii=False,indent=2),encoding='utf-8')
(ROOT/'results'/'advisor-summary.json').write_text(json.dumps(S,ensure_ascii=False,indent=2),encoding='utf-8')
with (OUT/'联合扫描统计.csv').open('w',encoding='utf-8-sig',newline='') as stream:
    writer=csv.DictWriter(stream,fieldnames=list(S['joint'][0]));writer.writeheader();writer.writerows(S['joint'])
print(json.dumps({'figures':[r['id'] for r in records],'parts':S['parts']},ensure_ascii=False))
