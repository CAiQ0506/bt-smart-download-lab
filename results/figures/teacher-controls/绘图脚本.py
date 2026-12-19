"""Draw teacher-requested controls directly from one preserved native run."""
import argparse,csv,hashlib,json,shutil,sys
from pathlib import Path
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--project',type=Path,default=Path(r'D:\BT智能下载扩展'))
parser.add_argument('--output',type=Path,default=Path(r'D:\BT客户端实训交付\智能下载研究\速度优先实验\导师要求对应效果图'))
parser.add_argument('--packages',type=Path)
args=parser.parse_args()
if args.packages:sys.path.insert(0,str(args.packages))
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.font_manager import fontManager
from matplotlib.ticker import MaxNLocator
from matplotlib.transforms import ScaledTranslation
font=next(p for p in [Path('C:/Windows/Fonts/simsun.ttc'),Path('/mnt/c/Windows/Fonts/simsun.ttc')] if p.is_file())
fontManager.addfont(str(font))
root=args.project;out=args.output;out.mkdir(parents=True,exist_ok=True)
main=root/'experiments/data/speed-main/results.json';rows=json.loads(main.read_text('utf-8'))
pool=[r for r in rows if r['variant']=='speed-auto' and r['scenario']=='reciprocal' and r['success']]
assert len(pool)==3
selected=sorted(pool,key=lambda r:r['seconds'])[1]
path=root/'experiments/data/speed-main/trials'/selected['tag']/'controller.json'
states=json.loads(path.read_text('utf-8'));x=[s['seconds'] for s in states];end=selected['seconds']
assert selected['verified_pieces']==257 and selected['matched_files']==128
assert {s['piece_strategy'] for s in states}=={'shortest'}
style={'font.family':'SimSun','font.size':11,'axes.labelsize':11,'axes.titlesize':12,
       'xtick.labelsize':10,'ytick.labelsize':10,'legend.fontsize':9,
       'text.color':'black','axes.labelcolor':'black','xtick.color':'black','ytick.color':'black',
       'axes.edgecolor':'black','axes.spines.top':False,'axes.spines.right':False,
       'axes.linewidth':.8,'axes.unicode_minus':False,'pdf.fonttype':42,'svg.fonttype':'none',
       'savefig.facecolor':'white','figure.facecolor':'white'}
target='#aa7447';actual='#327f76';grant='#b88d5b';figures=[]

def decorate(ax,ylabel):
    ax.set_ylabel(ylabel);ax.set_xlim(0,end);ax.set_ylim(bottom=0)
    ax.yaxis.set_major_locator(MaxNLocator(integer=True,nbins=5))
    ax.grid(axis='y',color='#d8d8d8',lw=.6,ls=':');ax.set_axisbelow(True)
    handles,labels=ax.get_legend_handles_labels()
    shift=-22 if ax.get_subplotspec().is_last_row() else -5
    transform=ax.transAxes+ScaledTranslation(0,shift/72,ax.figure.dpi_scale_trans)
    ax.legend(loc='upper right',bbox_to_anchor=(1,0),bbox_transform=transform,ncol=len(labels),frameon=False,
              borderaxespad=0,columnspacing=1.5,handlelength=2)

def pair(ax,goal,observed,ylabel,title,observed_label='实际活动数量'):
    ax.step(x,[s[goal] for s in states],where='post',color=target,lw=1.6,ls='--',label='控制器目标')
    ax.step(x,[s[observed] for s in states],where='post',color=actual,lw=1.6,label=observed_label)
    decorate(ax,ylabel);ax.set_title(title,loc='left',pad=8)

def save(fig,name,description):
    for extension in ['png','pdf','svg']:fig.savefig(out/(name+'.'+extension),dpi=400,facecolor='white')
    figures.append({'name':name,'description':description,'kind':'single native run, not averaged replicates',
                    'width_cm':round(fig.get_figwidth()*2.54,2),'height_cm':round(fig.get_figheight()*2.54,2)})
    plt.close(fig)

with plt.rc_context(style):
    fig,axes=plt.subplots(3,1,figsize=(10,6.7),sharex=True,layout='constrained')
    pair(axes[0],'peers_target','peers_active','Peer数量','（a）下载来源：配置上限与持有在途请求的实际来源')
    pair(axes[1],'threads_target','threads_actual','工作线程数','（b）工作线程：目标与实际工作者')
    ax=axes[2]
    ax.step(x,[s['regular_optimized'] for s in states],where='post',color=actual,lw=1.8,label='优化后的普通名额 K')
    ax.step(x,[s['regular_before'] for s in states],where='post',color='black',ls=':',lw=1.2,label='普通名额对照初值 4')
    ax.step(x,[s['granted'] for s in states],where='post',color=grant,ls='--',lw=1.4,label='实际总授权（含乐观名额）')
    decorate(ax,'授权数量');ax.set_title('（c）普通非阻塞名额：对照初值、优化值与实际授权',loc='left',pad=8)
    axes[-1].set_xlabel('客户端启动后的时间（秒）',labelpad=42)
    fig.supxlabel('同一128文件互惠下载实测；乐观名额单独固定为1。初值4为对照值，优化值是同一普通名额的调整结果。',fontsize=10)
    save(fig,'01-来源线程与普通非阻塞名额实时调整','P/T/K的原始遥测；peers_active是持有待完成请求的来源数量，不等同远端Unchoke数量。')

    fig,axes=plt.subplots(2,1,figsize=(10,4.7),sharex=True,layout='constrained')
    pair(axes[0],'blocks_target','blocks_active','数据块数','（a）同时下载的数据块：预算与实际占用')
    pair(axes[1],'slices_target','slices_pending','待完成切片数','（b）切片请求：预算与实际在途量',observed_label='实际待完成请求')
    axes[-1].set_xlabel('客户端启动后的时间（秒）',labelpad=42)
    fig.supxlabel('与图01为同一轮；下调目标后先收齐已有请求，实际数量可暂时高于新目标，硬上限继续有效。',fontsize=10)
    save(fig,'02-同时下载的块与切片数量实时调整','块与片的原始目标及实际状态，保留目标缩小时的排空过渡。')

    fig,axes=plt.subplots(2,1,figsize=(10,4.8),sharex=True,layout='constrained')
    piece={'sequential':0,'rarest':1,'shortest':2}
    axes[0].step(x,[piece[s['piece_strategy']] for s in states],where='post',color=actual,lw=2)
    axes[0].set(yticks=[0,1,2],yticklabels=['顺序选择','稀缺优先','短块优先'],ylim=(-.25,2.4))
    axes[0].set_title('（a）数据块选择规则：本轮保持短块优先',loc='left',pad=9)
    axes[0].text(.02,.12,'其他两类规则未在该轮遥测中出现',transform=axes[0].transAxes,fontsize=10,
                 bbox={'facecolor':'white','edgecolor':'none','pad':3})
    sliced={'contiguous':0,'interleave':1}
    axes[1].step(x,[sliced[s['slice_strategy']] for s in states],where='post',color=target,lw=2)
    axes[1].set(yticks=[0,1],yticklabels=['连续补齐','交错请求'],ylim=(-.25,1.4))
    axes[1].set_title('（b）切片选择规则：随联合配置发生实际切换',loc='left',pad=9)
    for ax in axes:
        ax.set_xlim(0,end);ax.grid(axis='y',color='#d8d8d8',ls=':',lw=.6);ax.set_axisbelow(True)
    axes[-1].set_xlabel('客户端启动后的时间（秒）')
    fig.supxlabel('原生客户端遥测，按原始采样作阶梯显示；本轮块规则保持短块优先，切片规则出现实际切换。',fontsize=10)
    save(fig,'03-数据块与切片选择策略的实际轨迹','仅绘制日志已记录的块规则与切片规则；本轮块规则没有切换。')

for extension in ['png','pdf','svg']:
    shutil.copy2(root/'results/figures/speed'/('01-速度优先与前期版本对比.'+extension),out/('04-下载速度优化前后实测对比.'+extension))
figures.append({'name':'04-下载速度优化前后实测对比','kind':'complete-time medians and all successful raw observations; n=3; min-max ranges',
                'source':'results/figures/speed/01-速度优先与前期版本对比.png'})
with (out/'该轮实时记录.csv').open('w',encoding='utf-8-sig',newline='') as stream:
    writer=csv.DictWriter(stream,fieldnames=list(states[0]));writer.writeheader();writer.writerows(states)
inputs=[main,path,root/'results/speed-summary.json']
manifest={'selected_run':selected['tag'],'selection':'middle complete duration among the three successful reciprocal runs',
          'actual_complete_seconds':end,'telemetry_last_seconds':x[-1],'telemetry_rows':len(states),'files':128,'pieces':257,
          'input_sha256':{str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest() for p in inputs},
          'transform':'unmodified telemetry, post-step display, no smoothing or invented endpoint samples',
          'interpretation':'P is source scheduling budget; K is local ordinary upload grant budget. Initial K and optimized K refer to one variable. O is separate.',
          'figures':figures,'outputs_sha256':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in out.glob('*') if p.suffix in ['.png','.pdf','.svg','.csv']}}
(out/'图表来源与口径.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
(out/'说明.md').write_text('''# 导师要求对应的实测效果图

图01对应下载来源、普通非阻塞名额优化前后、线程数量；图02对应同时下载的块与切片数量；图03直接显示块与切片选择规则；图04比较实际完整耗时。

前三张均取自同一轮原生客户端互惠下载日志，选择三次成功运行中完整耗时居中的一轮。它完成128文件与257块，耗时约10.110秒；最后一条遥测约10.004秒，不补造结束采样。

普通名额的对照初值4和优化后的K是同一变量的前后值。乐观名额单独固定1，实际总授权包含它。下载来源实际数量统计持有待完成请求的来源，并非远端Unchoke数量。

本轮块规则始终为短块优先，切片规则实际在连续补齐和交错请求之间切换。不能把“可按条件选策略”解释成每轮必须切换所有策略。

速度对比图包含五类受控条件中的四类，圆点为各轮原始耗时、柱为中位数、误差线为最小至最大值。少来源高延迟条件中，原在线版28.679秒、速度优先自动版14.760秒，降低48.53%；其他条件不一定改善，不能声称全局最佳。

PNG为400 dpi，另提供PDF和SVG。全部文字宋体黑色，图线保留暖色与绿色；原始CSV、来源摘要和绘图脚本一并保存。
''',encoding='utf-8')
if Path(__file__).resolve().parent!=out.resolve():shutil.copy2(__file__,out/'绘图脚本.py')
print(json.dumps({'output':str(out),'run':selected['tag'],'complete_seconds':end,'figures':len(figures)},ensure_ascii=False))
