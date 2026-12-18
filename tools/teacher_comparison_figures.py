"""Urgent, audited comparisons from the immutable 129 native TCP trials."""
import argparse,csv,hashlib,json,statistics,sys
from pathlib import Path
BASE=Path(__file__).resolve().parent
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--study',type=Path);parser.add_argument('--output',type=Path)
parser.add_argument('--packages',type=Path);parser.add_argument('--font',type=Path)
args=parser.parse_args()
sys.path.insert(0,str(args.packages or BASE/'performance'/'python-packages'))
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.font_manager import fontManager
import numpy as np

project_copy=(BASE.parent/'results'/'prior-study').is_dir()
ROOT=args.study or (BASE.parent/'results'/'prior-study' if project_copy else Path(r'D:\BT智能下载研究\formal-study'))
OUT=args.output or (BASE.parent/'results'/'figures'/'prior' if project_copy else Path(r'D:\BT客户端实训交付\智能下载研究\导师答疑与扩展\优先交付对比图'))
OUT.mkdir(parents=True,exist_ok=True)
font=args.font or next((p for p in [Path('C:/Windows/Fonts/simsun.ttc'),Path('/mnt/c/Windows/Fonts/simsun.ttc')] if p.is_file()),None)
if font is None:raise SystemExit('Provide a SimSun/Songti font with --font')
fontManager.addfont(str(font))
STYLE={'font.family':'SimSun','font.size':10,'axes.labelsize':10,'axes.titlesize':11,
 'xtick.labelsize':9,'ytick.labelsize':9,'legend.fontsize':9,
 'text.color':'black','axes.labelcolor':'black','xtick.color':'black','ytick.color':'black',
 'axes.edgecolor':'black','axes.linewidth':.7,'axes.spines.top':False,
 'axes.spines.right':False,'axes.unicode_minus':False,'pdf.fonttype':42,
 'svg.fonttype':'none','savefig.facecolor':'white','figure.facecolor':'white'}
DATA={p:json.loads((ROOT/p/'results.json').read_text(encoding='utf-8'))
      for p in ['download','public','threads','unchoke']}
COLORS=['#8C939D','#BD8B54','#397D72']
VARIANTS=['old-12','fixed','intelligent']
LABELS=['课程多线程旧版\n12 线程','新内核固定版\n4 线程','在线智能版\n自动线程']
RECORDS=[]

def save(fig,name,description,inputs):
    for ext in ['png','pdf','svg']:fig.savefig(OUT/(name+'.'+ext),dpi=400,facecolor='white')
    RECORDS.append({'id':name,'description':description,'inputs':inputs,
        'width_cm':round(fig.get_figwidth()*2.54,2),'height_cm':round(fig.get_figheight()*2.54,2),
        'font':'SimSun','text_color':'black','estimator':'median','interval':'minimum to maximum',
        'raw_points':'all independent trials shown; failures explicitly marked'})
    plt.close(fig)

def light_grid(ax):
    ax.grid(axis='y',color='#D7DBDE',lw=.5,ls=':',zorder=0);ax.set_axisbelow(True)

def points(ax,rows,key,labels=None):
    for i,v in enumerate(VARIANTS):
        rr=[r for r in rows if r['variant']==v]
        values=[r[key] for r in rr if r['success'] and r[key] is not None]
        if values:
            m=statistics.median(values)
            ax.bar(i,m,width=.56,color=COLORS[i],edgecolor='black',lw=.6,zorder=2)
            ax.errorbar([i],[m],yerr=[[m-min(values)],[max(values)-m]],fmt='none',
                ecolor='black',capsize=3,lw=.9,zorder=4)
            ax.scatter(np.linspace(i-.09,i+.09,len(values)),values,
                s=17,facecolor='white',edgecolor='black',lw=.6,zorder=5)
            ax.annotate(f'{m:.2f}',(i,max(values)),xytext=(0,7),textcoords='offset points',
                ha='center',fontsize=9,color='black')
        failed=[r for r in rr if not r['success']]
        if failed:
            cutoff=max(r['seconds'] for r in failed)
            ax.scatter(np.linspace(i-.09,i+.09,len(failed)),[r['seconds'] for r in failed],marker='x',s=30,lw=1,color='black',zorder=5)
            ax.annotate(f'{len(failed)}/{len(rr)} 未完成',(i,cutoff),xytext=(0,8),
                textcoords='offset points',ha='center',fontsize=9)
    ax.set_xticks(range(3),labels or LABELS);ax.set_xlim(-.6,2.6);ax.set_ylim(bottom=0);light_grid(ax)

with plt.rc_context(STYLE):
    fig,axes=plt.subplots(2,2,figsize=(7.85,5.6),layout='constrained')
    for ax,s,title in zip(axes.flat,['uniform','heterogeneous','changing','rare-leave'],
            ['（a）各来源速度相同','（b）各来源速度不同','（c）下载中交换快慢','（d）稀缺分片持有者离场']):
        rr=[r for r in DATA['download'] if r['scenario']==s]
        points(ax,rr,'seconds');ax.set_title(title);ax.set_ylabel('完整下载耗时（秒）')
        ax.set_ylim(0,8.7)
    fig.supxlabel('80 个文件、40 MiB；每组 3 轮。柱为中位数，误差线为范围，圆点为实测，叉号为未完成。',fontsize=9)
    save(fig,'01-智能与课程版本对比','相同真实 TCP 供数条件下，课程旧版与两个新内核版本的全量耗时。',
         ['download/results.json'])

    fig,axes=plt.subplots(1,3,figsize=(6.55,3.55),layout='constrained')
    for ax,key,title,ylabel in zip(axes,['seconds','cpu_seconds','peak_rss_mib'],
            ['（a）下载耗时','（b）CPU 消耗','（c）内存消耗'],
            ['完整下载耗时（秒）','累计 CPU 时间（秒）','峰值 RSS（MiB）']):
        points(ax,DATA['public'],key,['课程旧版\nT=12','固定版\nT=4','在线版\n自动']);ax.set_title(title);ax.set_ylabel(ylabel);ax.margins(y=.18)
        ax.tick_params(axis='x',labelsize=8.5)
    fig.supxlabel('397 文件；本机 HTTP Tracker 与 16 个 TCP Peer。\n相同数据、每组 3 轮。',fontsize=9)
    save(fig,'02-397文件速度与资源','保留实际公开种子内容的本机受控传输，不能解读为公网测速。',['public/results.json'])

    fig,axes=plt.subplots(1,2,figsize=(7.85,3.55),layout='constrained')
    summary=[]
    for variant,color,marker,label in [('fifo',COLORS[0],'s','原单窗口速率授权'),
                                       ('fixed',COLORS[2],'o','优化后 EWMA 授权')]:
        means=[];cpus=[]
        for k in [1,2,4,6,8]:
            rr=[r for r in DATA['unchoke'] if r['variant']==variant and r['regular']==str(k)]
            rates=[]
            for r in rr:
                amount=0
                with (ROOT/'unchoke'/'trials'/r['tag']/'wire.csv').open() as stream:
                    for e in csv.DictReader(stream):
                        if e['direction']=='upload' and 0<=float(e['seconds'])<=7.5:amount+=int(e['bytes'])
                rates.append(amount/1048576/7.5)
            m=statistics.median(rates);means.append(m)
            summary.append({'policy':variant,'K':k,'O':1,'T':4,'rates':rates,'median':m})
            axes[0].errorbar([k],[m],yerr=[[m-min(rates)],[max(rates)-m]],fmt='none',
                ecolor=color,lw=.8,capsize=2)
            axes[0].scatter([k-.045,k,k+.045],rates,s=12,edgecolor='black',facecolor='white',lw=.5,zorder=3)
            cpus.append(statistics.median(r['cpu_seconds'] for r in rr))
        axes[0].plot([1,2,4,6,8],means,marker=marker,color=color,lw=1.4,label=label)
        axes[1].plot([1,2,4,6,8],cpus,marker=marker,color=color,lw=1.4,label=label)
    axes[0].axhline(4,ls='--',color='black',lw=.7)
    axes[0].set(title='（a）增加名额的吞吐收益',ylabel='有效上传速率（MiB/s）',ylim=(0,4.5))
    axes[0].legend(loc='lower right',frameon=False,fontsize=8)
    axes[1].set(title='（b）授权数量的计算代价',ylabel='累计 CPU 时间（秒）',ylim=(0,None))
    for ax in axes:ax.set(xlabel='普通授权名额 K',xticks=[1,2,4,6,8]);light_grid(ax)
    fig.supxlabel('现有扫描仅固定 O = 1、T = 4；可以比较 K，尚不能证明乐观槽 1 或“4+1”最优。',fontsize=9)
    save(fig,'03-四加一槽的现有证据','按原始 wire 时间戳重算 7.5 秒窗口；12 个接收端，总发送预算 4 MiB/s。',
         ['unchoke/results.json','unchoke/trials/*/wire.csv'])

    fig,axes=plt.subplots(1,2,figsize=(7.85,3.55),layout='constrained')
    for ax,key,ylabel in zip(axes,['seconds','peak_rss_mib'],['完整下载耗时（秒）','峰值 RSS（MiB）']):
        med=[];lo=[];hi=[]
        for t in [1,2,4,8,12,16]:
            v=[r[key] for r in DATA['threads'] if r['workers']==str(t)]
            m=statistics.median(v);med.append(m);lo.append(m-min(v));hi.append(max(v)-m)
            ax.scatter([t]*3,v,s=13,facecolor='white',edgecolor='black',lw=.6,zorder=4)
        ax.errorbar([1,2,4,8,12,16],med,yerr=[lo,hi],fmt='o-',color=COLORS[2],lw=1.3,ms=4,capsize=3)
        ax.set(xlabel='工作线程数 T',ylabel=ylabel,xticks=[1,2,4,8,12,16],ylim=(0,None));light_grid(ax)
    axes[0].set_title('（a）单线程与多线程的完整耗时');axes[1].set_title('（b）线程增加带来的内存开销')
    fig.supxlabel('同一新内核与异速来源，每档 3 轮；线程 T 与授权槽 K、O 是不同维度。',fontsize=9)
    save(fig,'04-单多线程实测对比','两轴均从零起始，保留小幅性能差异的实际量级。',['threads/results.json'])

aggregates=[]
for phase in ['download','public']:
    for scenario in sorted({r['scenario'] for r in DATA[phase]}):
        for variant in VARIANTS:
            rr=[r for r in DATA[phase] if r['scenario']==scenario and r['variant']==variant]
            if not rr:continue
            vals=[r['seconds'] for r in rr if r['success']]
            aggregates.append({'phase':phase,'scenario':scenario,'variant':variant,'runs':len(rr),
                'successes':sum(r['success'] for r in rr),'median_s':statistics.median(vals) if vals else None,
                'raw_seconds':[r['seconds'] for r in rr]})
meta={'figures':RECORDS,'comparisons':aggregates,'slots':summary,
      'source_sha256':{str(ROOT/p/'results.json'):hashlib.sha256((ROOT/p/'results.json').read_bytes()).hexdigest()
                       for p in DATA}}
(OUT/'图表来源与统计.json').write_text(json.dumps(meta,ensure_ascii=False,indent=2),encoding='utf-8')
with (OUT/'实测对比数据.csv').open('w',encoding='utf-8-sig',newline='') as stream:
    writer=csv.DictWriter(stream,fieldnames=list(aggregates[0]));writer.writeheader();writer.writerows(aggregates)
print(json.dumps({'output':str(OUT),'comparisons':aggregates,'slots':summary},ensure_ascii=False))
