"""Append the advisor's empirical study to the reviewed Songti course report."""
import argparse,json,statistics,sys
from copy import deepcopy
from pathlib import Path
from docx import Document
from docx.shared import Cm,Pt,RGBColor
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT,WD_CELL_VERTICAL_ALIGNMENT
ROOT=Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--base',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
p.add_argument('--prior-figures',type=Path,required=True);p.add_argument('--screenshots',type=Path,required=True)
p.add_argument('--repo-url',required=True);a=p.parse_args()
S=json.loads((ROOT/'results'/'advisor-summary.json').read_text(encoding='utf-8'))
M=json.loads((ROOT/'models'/'training-summary.json').read_text(encoding='utf-8'))
inference=json.loads((ROOT/'results'/'inference-performance.json').read_text(encoding='utf-8'))
figs=ROOT/'results'/'figures'/'advisor'
doc=Document(a.base)

def font(run,size=12,bold=False):
    run.font.name='宋体';run.font.size=Pt(size);run.font.bold=bold;run.font.color.rgb=RGBColor(0,0,0)
    props=run._element.get_or_add_rPr();rfont=props.find(qn('w:rFonts'))
    if rfont is None:rfont=OxmlElement('w:rFonts');props.insert(0,rfont)
    for k in ['ascii','hAnsi','eastAsia','cs']:rfont.set(qn('w:'+k),'宋体')
    for k in ['asciiTheme','hAnsiTheme','eastAsiaTheme','cstheme']:
        rfont.attrib.pop(qn('w:'+k),None)

def para(text,size=12,center=False,bold=False):
    p=doc.add_paragraph();p.paragraph_format.line_spacing=Pt(18 if size==12 else size*1.35)
    p.paragraph_format.space_after=Pt(4);p.paragraph_format.space_before=Pt(0)
    if center:p.alignment=WD_ALIGN_PARAGRAPH.CENTER
    elif size==12:p.paragraph_format.first_line_indent=Pt(24)
    font(p.add_run(str(text)),size,bold);return p

def heading(title):
    p=doc.add_paragraph(style='Heading 1');p.paragraph_format.page_break_before=True
    p.paragraph_format.space_before=Pt(0);p.paragraph_format.space_after=Pt(11)
    p.paragraph_format.first_line_indent=Pt(0);p.paragraph_format.keep_with_next=True
    font(p.add_run(title),15,True);p.paragraph_format.line_spacing=1.2

figure_number=19
def figure(file,caption,note=''):
    global figure_number
    figure_number+=1
    p=doc.add_paragraph();p.alignment=WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.line_spacing=1.0;p.paragraph_format.space_before=Pt(4);p.paragraph_format.space_after=Pt(1)
    p.paragraph_format.keep_with_next=True;p.add_run().add_picture(str(file),width=Cm(16.6))
    cap=para(f'图 {figure_number}　{caption}',10.5,True);cap.paragraph_format.keep_with_next=bool(note)
    if note:para('注：'+note,10.5)

def table(title,headers,rows,widths=None):
    t=para(title,10.5,True);t.paragraph_format.keep_with_next=True
    tab=doc.add_table(rows=1,cols=len(headers));tab.alignment=WD_TABLE_ALIGNMENT.CENTER;tab.autofit=False
    widths=widths or [16.6/len(headers)]*len(headers)
    for column,width in zip(tab.columns,widths):column.width=Cm(width)
    borders=OxmlElement('w:tblBorders')
    for name in ['top','left','bottom','right','insideH','insideV']:
        edge=OxmlElement('w:'+name);edge.set(qn('w:val'),'single' if name in ['top','bottom'] else 'nil')
        edge.set(qn('w:color'),'000000');edge.set(qn('w:sz'),'8');borders.append(edge)
    tab._tbl.tblPr.append(borders)
    for values in [headers,*rows]:
        cells=tab.rows[0].cells if values is headers else tab.add_row().cells
        for i,(cell,value) in enumerate(zip(cells,values)):
            cell.width=Cm(widths[i]);cell.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER
            p=cell.paragraphs[0];p.paragraph_format.first_line_indent=Pt(0)
            p.paragraph_format.line_spacing=Pt(14);p.paragraph_format.space_after=Pt(2);p.paragraph_format.space_before=Pt(2)
            p.alignment=WD_ALIGN_PARAGRAPH.LEFT if i==0 else WD_ALIGN_PARAGRAPH.CENTER
            font(p.add_run(str(value)),10.5,values is headers)
            if values is headers:
                p.paragraph_format.keep_with_next=True
                tcpr=cell._tc.get_or_add_tcPr();cb=OxmlElement('w:tcBorders');bottom=OxmlElement('w:bottom')
                for k,v in [('val','single'),('color','000000'),('sz','6')]:bottom.set(qn('w:'+k),v)
                cb.append(bottom);tcpr.append(cb)

def code(text):
    p=doc.add_paragraph();p.paragraph_format.first_line_indent=Pt(0)
    p.paragraph_format.line_spacing=Pt(13);p.paragraph_format.space_after=Pt(8)
    font(p.add_run(text.strip()),10.5)

def fmt(value,n=3):return '未完成' if value is None else f'{value:.{n}f}'
def select(key,**values):return next(r for r in S[key] if all(r.get(k)==v for k,v in values.items()))
def cell_name(r):return f'T={r["T"]}，K={r["K"]}，O={r["O"]}'
def figure_path(prefix):return next(figs.glob(prefix+'-*.png'))
new_runs=sum(v['runs'] for v in S['parts'].values())
new_success=sum(v['successes'] for v in S['parts'].values())
assert S['parts']['model-evaluation']['runs']==60

# Keep the first 24 pages as the documented earlier study; update their cover
# paragraph to distinguish old evidence from the newly appended experiments.
for p0 in doc.paragraphs:
    if p0.text=='智能下载策略与性能对比研究':
        p0.clear();font(p0.add_run('智能下载与深度学习性能研究'),20,True)
    elif p0.text.startswith('正式实验共 129 次'):
        p0.clear();font(p0.add_run(f'前期实验共 129 次，126 次完成，3 次未完成均为旧版在稀缺来源离场后缺少四个块。导师补充研究新增 {new_runs} 次独立原生实验，完成 {new_success} 次，系统检查课程基础版、线程与槽位组合，以及神经网络辅助调度。前期结果保留在正文，新增方法、结果与接口说明置于后续补充章节。'),12)
    elif p0.text=='主要研究结果':
        p0.clear();font(p0.add_run('前期主要研究结果'),10.5)

heading('补充一 课程基线与智能下载的实际效果')
old1=select('course',T=1);old12=select('course',T=12)
new1=select('download_seconds',scenario='uniform',T=1)
para('导师首先提出，智能下载是否优于课程作业，现有结果是否已经最好。为回答这一问题，本次重新运行课程基础单线程版，同时保留旧内核的 4 和 12 线程对照。所有版本使用同一份 80 文件载荷、同样的供数条件和完整落盘口径。下载结束后核对分片及文件内容，界面动画不参与计时。')
figure(figure_path('09'),'课程基础单线程与新内核的直接比较','每档三轮；柱为中位数，误差线为最小至最大值，空心圆为独立实测。')
table('同速供数条件下的基线结果',['版本','线程 T','完整耗时中位数','成功轮次'],
      [['课程基础版',r['T'],fmt(r['median'])+' s',f'{r["successes"]}/{r["runs"]}'] for r in sorted(S['course'],key=lambda r:r['T'])]+
      [['新内核',1,fmt(new1['median'])+' s',f'{new1["successes"]}/{new1["runs"]}']],[4.2,2.1,6.0,4.3])
para(f'课程基础单线程版的耗时中位数为 {fmt(old1["median"])} 秒，新内核单线程为 {fmt(new1["median"])} 秒。对完整任务而言，后者约为前者的 {old1["median"]/new1["median"]:.2f} 倍吞吐。旧内核 12 线程为 {fmt(old12["median"])} 秒，说明旧版可以通过增加线程缓解连接等待，而新内核在一个线程中轮转处理多条连接。比较时应把执行结构的变化与在线学习的变化分别解释。')
para('这组结果只回答工程整体是否有改善。新内核还改变了请求窗口、块所有权、超时回收和文件同步，不能把相对课程基础版的全部提速都记在贪心、ε-greedy 或深度学习名下。下一步需要在相同新内核中比较固定参数与在线决策，这样才能评价学习机制本身的额外贡献。')
para('所有对照都完成同样的 80 个文件和 161 个分片，提速没有以省略校验或放宽请求边界为代价。这里优化的是连接等待与有用工作的组织方式，内容完整性仍由确定性的校验和写入路径保证。')

heading('补充二 多文件效果与最优性的边界')
para('前期 397 文件验收保留种子的原始 info 字典与真实内容，在本机 Tracker 和 16 个 TCP Peer 下比较完整任务。旧版 12 线程耗时中位数为 36.712 秒，新内核固定 4 线程为 4.262 秒，原在线智能版为 4.364 秒。智能版相对旧版耗时降低约 88.1%，约为 8.41 倍吞吐；这说明工程改动有效，却不能证明在线控制总比固定设置更快。')
figure(a.prior_figures/'02-397文件速度与资源.png','397 文件任务的下载与资源对照','同一公开种子内容经本机 TCP 传输；CPU 为多线程累计时间，内存为峰值 RSS。')
para('固定版比在线版少约 0.10 秒，差距约占固定版耗时的 2.38%。在线版需要在启动阶段观测候选动作，后续随机探索也会消耗时间；稳定而短的任务未必能收回这些成本。反过来，预先固定参数需要事先知道环境，环境改变后原设置也可能失效。两种方案的适用条件应同时写出，不能只报告对自己有利的一个比较对象。')
table('本报告区分的三种最佳',['目标','选择依据','需要保留的证据'],[
 ['最高吞吐','已测候选中吞吐中位数最高','每个候选的全部独立轮次'],
 ['接近峰值且节约资源','达到峰值一定比例后减少线程和名额','吞吐与 CPU、RSS 一并呈现'],
 ['在线实际效果','包含校准、探索、调整的完整运行','启动到结束的真实时间和轨迹']],[4.0,6.2,6.4])
para('因此，本报告使用“已测范围内最快”而不使用“任何网络下最好”。有限种子、有限机器与三次重复不能提供全局最优证明。误差线保留三轮范围，用来展示本机波动；它不是置信区间，较小的差异也没有据此获得显著性保证。后续独立模型验收采用新一轮传输，避免把不同日期、不同负载或不同计时口径拼成一个看似更大的提升。')
para('资源消耗也是效果的一部分。图中在线版和固定版的 RSS 都高于旧版，CPU 时间则低于旧版。报告保留这些方向不同的变化，允许使用者根据下载速度、CPU 或内存约束选择方案。若只把最快下载柱单独截出，就会丢失做取舍所需的信息。')

heading('补充三 四加一的定义与实验依据')
para('本工程的 4+1 指四个普通上传授权名额 K，加一个额外乐观授权名额 O，最多同时允许五个感兴趣的对端从本机获取数据。原始协议说明中的四个允许下载名额包含感兴趣的乐观授权，因此“四个名额”与“4+1”不是同一计数口径。本次把 3+1 也放入扫描，用来检查总共四个名额的情形，但不把它称为对原协议排序和周期的完全复现。')
table('三个控制量的职责',['控制量','实际改变的内容','不应作出的推论'],[
 ['工作线程 T','并行执行和轮转服务的执行资源','T=8 不表示必须开放八个普通槽'],
 ['普通槽 K','依照当前观测选择的上传对象数量','本机授权不等于远端给本机授权'],
 ['乐观槽 O','给未被普通选择的 Peer 提供机会','O=1 是待验证参数，不是最优定理']],[3.1,6.5,7.0])
para('此前普通槽扫描固定 O=1、T=4，只改变 K。优化后的 K=4 吞吐中位数约为 3.506 MiB/s，K=6 约为 3.892 MiB/s。这已说明 4+1 在此前条件中不是吞吐最高的设置，但仍不能证明 O=1 最好，因为此前没有改变 O。若要解释四和一的依据，就必须分别测量它们的变化，并检查与线程数的相互作用。')
table('本次新增原生实验',['部分','配置与条件','轮次'],[
 ['槽位联合扫描','T={1,4,8}，K={3,4,6}，O={0,1,2}；两类容量',162],
 ['下载线程扫描','T={1,2,4,8,12,16}；三类供数',54],
 ['课程基础版复测','T={1,4,12}；同速来源',9],
 ['训练后独立验收','四种决策方式；下载三类、上传两类',60]],[3.7,10.4,2.5])
para('槽位实验的总上传预算固定为 4 MiB/s，12 个接收端拥有不同容量，另设在 6 秒窗口中点交换容量的条件。所有组合各重复三次，按固定随机种子打乱执行顺序。每轮只有一个被测客户端运行，避免多个实验竞争同一机器。原始命令、客户端二进制摘要和接收端字节记录均保存，构造载荷可由固定随机种子重建。')
para('实验中将普通授权周期设为 0.75 秒、线程周期设为 0.6 秒，以便在短窗口内观察决策变化。这是受控实验设置，并未验证公网长期互惠的全部行为。完整种子只向本机供数而不请求本机数据时，不把下载速度当作本机上传槽的训练奖励。下载和做种分开测量，使奖励与所控制的行为保持一致。')
para('从容量约束看，长期稳定吞吐受到总发送预算、已授权接收端容量之和以及执行层处理能力共同限制。令 B 表示本机预算，c_i 表示被授权接收端容量，C 表示执行层可处理的速率，可得到下列容量上界。这个上界解释为什么存在平台，但不能直接推出最优名额。')
para('G <= min(B, sum(c_i), C)',12,True)
para('普通槽过少时，已授权对象的总接收能力可能不足；名额继续增加后，如果已经达到本机预算，收益就会变小。乐观槽还承担发现未观测对象的任务，其价值取决于普通排序掌握了多少信息。线程主要影响 C，槽位影响接收端集合，二者通过共享预算发生联系，却不要求数值相等。')

heading('补充四 线程与槽位的联合扫描')
para('联合扫描的每个单元格来自三次独立运行。六个面板共用同一色标，数字为接收端固定窗口内核验的有效吞吐中位数。横向比较 K，纵向比较 O，面板之间比较线程 T；这样可以直接看出提高线程是否会改变槽位组合的相对表现。颜色只帮助定位，具体数值同时写在格内。')
figure(figure_path('05'),'线程与普通槽 乐观槽的联合扫描','每格三轮，中位数单位为 MiB/s；各面板统一使用 0 至 4 的色标。')
rows=[]
for scenario,label in [('upload','容量固定'),('changing','中途变化')]:
    for t in [1,4,8]:
        best=S['slots_at_each_T'][scenario][str(t)]['fastest']
        rows.append([label,t,f'{best["K"]}+{best["O"]}',fmt(best['median'])])
table('各线程下达到最高中位数的一个槽位组合',['接收条件','线程 T','K+O','中位 MiB/s'],rows,[4.7,3.2,3.2,5.5])
para('表中组合限定在 K={3,4,6}、O={0,1,2} 的网格内；中位数并列时列出其中一个，完整网格保留全部组合。它不是全部整数配置的最优解。微小差异需结合范围与资源消耗判断，不能把最后一位小数当成规律。当前数据可用于设计更细的扫描，本轮不因看到结果后再补入有利样本而改变既定口径。')

heading('补充五 单多线程中如何调整普通槽')
para('工作线程和授权名额管理不同资源。一个工作线程可在多条已连接的 Peer 之间轮转，把暂时没有数据的连接让给其他连接；普通槽和乐观槽则决定本机向哪些对端发送数据。因此，单线程变多线程后，需要重新测量资源约束，不能机械地把 4+1 变成 8+1 或 8+2。')
figure(figure_path('06'),'固定乐观槽时普通槽与线程的相互作用','O 固定为 1；分别比较总计四、五和七个上传授权；误差线为三轮范围。')
rows=[]
for scenario,label in [('upload','容量固定'),('changing','中途变化')]:
    for t in [1,4,8]:
        base=select('joint',scenario=scenario,T=t,K=4,O=1)
        best=S['slots_at_each_T'][scenario][str(t)]['fastest']
        rows.append([label,t,fmt(base['median']),f'{best["K"]}+{best["O"]}',fmt(best['median'])])
table('4+1 与该线程下的已测峰值',['条件','T','4+1 MiB/s','最快 K+O','最快 MiB/s'],rows,[3.8,1.8,3.8,3.4,3.8])
para('增加 T 可以减少某些 I/O 等待，但锁内状态更新、发送预算和接收端容量仍然共享。T 较小时，也可能已经具备足够的 I/O 交叠；T 增加以后，更多线程反而带来轮转、锁竞争和缓存开销。只有在增加线程确实带来吞吐收益时，才值得继续讨论更大的并发授权，而不是先假定线程与槽位必须同比增长。')
para('推荐配置使用吞吐门槛和资源成本两个步骤。先找出当前场景已测的吞吐峰值，再从达到其 98% 的候选中优先减少线程，其后减少总名额。98% 是本轮模型选参的工程容差，前期 95% 推荐口径仍保留在前文，二者不会混算。同一个环境可以同时给出纯吞吐最快值和资源推荐值，使用者应根据任务目标选择。')

heading('补充六 乐观槽的探索价值与代价')
para('乐观授权为普通排序尚未充分观测的 Peer 提供服务机会。O=0 可能保留较少的活跃上传路径，却让未入选对象长期没有展示能力的机会；O 增加能够扩大覆盖，也会占用共享发送预算。评价它时，应同时观察有效吞吐、服务到的 Peer 数量、首次载荷与公平性，不能预设更多或更少一定更好。')
figure(figure_path('07'),'固定普通槽时乐观探索的吞吐与服务覆盖','T=4、K=4；吞吐和覆盖分别作图，未服务对象不记为零秒延迟。')
rows=[]
for scenario,label in [('upload','容量固定'),('changing','中途变化')]:
    for o in [0,1,2]:
        r=select('joint',scenario=scenario,T=4,K=4,O=o)
        rows.append([label,o,fmt(r['median']),r['served_peers'],fmt(r['jain_fairness'])])
table('相同 T 和 K 下乐观槽的影响',['条件','O','MiB/s','服务 Peer 数','Jain 指数'],rows,[3.9,1.9,3.4,3.9,3.5])
para('Jain 指数按各接收端在固定窗口内实际核验的字节计算，等量分配时接近一。本实验的接收容量本来就不同，因此较高的公平指数不自动意味着更好的带宽利用；服务覆盖也只表示获得了有效载荷，不等于每个 Peer 都得到了相同速率。保留这些指标有助于看清目标之间的取舍，而不是用一个综合分数隐藏差别。')
para('这里的 O 是对 Peer 身份的探索，ε-greedy 则是对数量动作的探索。两者可以同时存在：前者寻找有潜力的连接，后者重新检查线程或普通槽档位。关闭其中一项不能被描述为关闭了全部探索。最终应按场景选择 O，而不是把默认值一解释成普遍的数学结论。')

heading('补充七 下载线程的场景差异与资源选择')
para('下载端另行扫描六个工作线程档位，保持同一内核和同一载荷，仅改变供数条件。左图从零呈现完整任务耗时，右图把各场景的单线程吞吐设为 100%，让读者同时看到差异的实际量级与相对大小。把两种视角并列，可以避免截短纵轴把小幅改善画成数量级变化。')
figure(figure_path('08'),'三类供数条件下的下载线程扫描','每档三轮；右图相对值按该场景单线程中位吞吐计算。')
rows=[]
for scenario,label in [('uniform','同速'),('heterogeneous','异速'),('changing','交换快慢')]:
    values=S['thread_recommendations'][scenario];fast=values['fastest'];resource=values['resource_recommendation']
    rows.append([label,fast['T'],fmt(fast['median']),resource['T'],fmt(resource['median']/fast['median']*100,2)+'%'])
table('速度最快与资源推荐分别报告',['条件','最快 T','MiB/s','资源推荐 T','保留峰值'],rows,[3.5,2.6,3.8,3.4,3.3])
para('线程数影响执行能力，活跃连接数和请求在途量决定是否有足够工作。若一个线程已经能在网络等待间隙完成准备和提交，再增加线程可能不改变瓶颈。CPU 或磁盘受限的负载可能得到不同结果。当前推荐仅覆盖本机、80 文件、12 个供数 Peer 与所列档位，不能硬编码为永久最佳线程数。')
para('原在线策略从少量线程起步，先补齐尚未观测的动作，再以 ε=0.1 继续探索。它的优点是不必预先知道最佳档位，代价是短任务需要支付校准成本。深度学习扩展试图复用已知场景下的离线经验，让客户端从更有依据的起点开始；是否获得额外收益，必须用后续完整传输验证，而不能由预测值代替。')
para('资源门槛的作用也需要解释。如果一线程已经达到峰值的 99%，资源优先策略可以选择一线程；追求极限吞吐时仍可以选择最高档。报告保留 CPU 和 RSS 原始结果，避免把“线程最少”和“性能最好”混为同一个概念。')

heading('补充八 深度学习如何接入实际客户端')
para('扩展采用 6→16→8→1 的 ReLU 多层感知机，分别拟合下载与上传配置的有效吞吐。输入为候选 T、K、O 以及明确给定的网络场景，输出为预测 MiB/s。三个固定随机种子训练的模型组成小型集成，选择接近预测峰值且资源较少的配置。网络场景来自本次实验设置，本版本没有把它描述为对任意公网自动识别。')
figure(figure_path('10'),'真实神经网络训练与验证误差','固定展示 seed=17 的训练过程；损失为标准化均方误差，纵轴为对数轴。')
code('预测吞吐 = MLP(候选线程, 普通槽, 乐观槽, 场景)\n写入先验 = 预测吞吐 × 1048576\nQ[a] ← 预测的字节速率\n执行真实传输，得到当前窗口收益 r\nQ[a] ← 0.65 Q[a] + 0.35 r\nε-greedy 选择下一档，执行层调整原生线程或授权')
para('训练显式实现前向传播、反向传播与 Adam，使用有限差分核对梯度。模型权重导出为 JSON，推理只依赖标准库。推理结果通过经过校验的先验文件传给 C 客户端，C 端只接受合法、升序、不重复的候选及有限非负收益。日志中的 SMART_NEURAL_PRIOR 证明读取了先验，SMART_STATE 则记录真实运行档位。')
para('模型固定版只使用神经网络选出的配置；模型混合版把预测作为起始估计，后续由真实载荷反馈更新。两者都运行原生客户端，不用曲线模拟下载。该方法属于监督吞吐预测与在线探索的结合，没有实现带目标网络和回放缓冲的 DQN，因此不以深度强化学习的训练结果命名。')
para('多层网络让不同配置共享参数，可以学习线程、槽位与场景之间的非线性关系；表格学习器则主要为各档分别保存估计。不过，当前样本和场景较少，收益也可能主要来自离线经验复用。后续应增加线性回归、直接查表等对照，检验深层结构是否有必要，不能因为使用神经网络就认定它更优。')

heading('补充九 数据划分与独立预测误差')
para('每个完整协议运行作为一个样本。第 1 次重复训练，第 2 次重复选择训练轮数，固定轮数后在前两次上重拟合，第 3 次重复作为测试。归一化也只读取前两次数据。没有把同一轮的相邻窗口拆成训练和测试样本，因而避免把强相关窗口当作独立证据。模型文件保存训练数据摘要、结构、权重与测试标签，便于复核。')
figure(figure_path('11'),'完整独立运行中的预测与实测','虚线表示预测等于实测；测试数据未用于训练、归一化和训练轮数选择。')
rows=[]
for role,label in [('download','下载'),('upload','上传')]:
    r=next(r for r in M['training'] if r['role']==role)
    rows.append([label,r['n'],fmt(r['mae_mib_s']),fmt(r['rmse_mib_s']),fmt(r['r_squared'],4)])
table('留出完整运行的预测误差',['模型','测试轮数','MAE MiB/s','RMSE MiB/s','R²'],rows,[2.8,3.0,3.6,3.8,3.4])
para('这种划分检验已知拓扑、已知场景和已见档位的独立重复运行。它没有证明模型对未见机器、未见种子或公网拥塞也能保持同样误差。尤其下载训练样本较少，模型容量相对数据量并不小，仍存在过拟合风险；集成和验证选择只能降低部分波动，不能替代更多样本和外部测试。')
para('预测误差小也不等于选参收益一定大。若多个线程档位的真实吞吐非常接近，即使预测误差在平均意义上较小，也可能改变最快档的排序；资源门槛又可能主动选择稍慢的档位。真正需要检验的是加载模型后的完整任务，而不是只展示训练损失下降或散点靠近对角线。')
para('模型缺失或场景超出训练范围时，接口会返回原在线调度方案。对于正常范围内的请求，模型输出用于建议和起步估计，不作为完整性校验的依据。分片 SHA-1、跨文件写入和落盘内容检查仍由现有确定性模块负责，学习器不会获得绕过校验的权限。')

heading('补充十 训练后的独立下载验收')
para('模型训练结束后，使用新的随机种子重新驱动本机 Tracker 和 TCP Peer。比较固定 4+1、原 ε-greedy、模型固定配置和模型加在线反馈四种方式，每种供数条件各运行三次。模型不读取这些新结果来重新训练、改变阈值或挑选展示轮次。图中全部为真实完整下载耗时，预测吞吐没有混入测量柱。')
figure(figure_path('12'),'四种决策方式的独立下载验收','新启动的原生客户端，每组独立三轮；范围为最小至最大值。')
rows=[]
names={'fixed-4+1':'固定 4+1','epsilon':'原在线','deep-fixed':'模型固定','deep-hybrid':'模型混合'}
for scenario,label in [('uniform','同速'),('heterogeneous','异速'),('changing','交换快慢')]:
    rows.append([label,*[fmt(select('evaluation_seconds',role='download',scenario=scenario,policy=policy)['median']) for policy in names]])
table('完整耗时中位数对照 单位秒 每格三轮均完成',['来源条件',*names.values()],rows,[3.4,3.3,3.3,3.3,3.3])
comparisons=[]
for scenario,label in [('uniform','同速'),('heterogeneous','异速'),('changing','交换快慢')]:
    baseline=select('evaluation_seconds',role='download',scenario=scenario,policy='fixed-4+1')['median']
    mixed=select('evaluation_seconds',role='download',scenario=scenario,policy='deep-hybrid')['median']
    change=(mixed/baseline-1)*100
    comparisons.append(f'{label}条件下，模型混合版为 {fmt(mixed)} 秒，相对固定版耗时'+('增加' if change>=0 else '降低')+f' {abs(change):.2f}%')
para('；'.join(comparisons)+'。下载收益没有在三个场景中一致出现。模型混合版保留后续探索，不会永远使用启动时预测的线程数；它应按整轮结果评价，不能只展示最后窗口的瞬时速度。')
para('监督模型预测的是完整试验的平均吞吐，在线学习器看到的是短窗口收益，两者存在统计口径差异。本扩展把先验当作可修正的启发式，并未把它当作无偏的最优价值函数。独立传输的作用就是检查这种连接是否在当前工程中产生实际效果。')
para('四种方案共用请求优先级、块所有权和文件同步机制，因此这里的局部差异主要用于评价数量决策。下载结果没有一致改善，说明当前任务中执行内核已经解决了主要瓶颈，不能只靠增加模型深度期待进一步的大幅提速。')

heading('补充十一 独立上传验收与奖励方向')
para('上传验收继续使用固定 6 秒接收窗，以对端已收到并核验的载荷计算吞吐。固定版使用 T=4、K=4、O=1；原在线版自动选择线程和普通槽；模型固定版使用预测配置；模型混合版固定预测线程数，并用真实上传收益更新普通槽。下载与上传奖励分别说明，避免让没有下载载荷的纯做种线程学习器被零下载收益误导。')
figure(figure_path('13'),'训练后独立上传的有效吞吐','两类接收容量，每组独立三轮；总发送预算为 4 MiB/s。')
rows=[]
for scenario,label in [('upload','容量固定'),('changing','中途变化')]:
    rr=[select('evaluation',role='upload',scenario=scenario,policy=policy) for policy in names]
    rows.append([label,*[fmt(r['median'])+' / '+fmt(r['cpu_seconds']) for r in rr]])
table('有效吞吐与累计 CPU 对照 每格依次为 MiB/s 与秒',['接收条件',*names.values()],rows,[3.4,3.3,3.3,3.3,3.3])
upload_effects=[]
for scenario,label in [('upload','容量固定'),('changing','中途变化')]:
    baseline=select('evaluation',role='upload',scenario=scenario,policy='fixed-4+1')['median']
    mixed=select('evaluation',role='upload',scenario=scenario,policy='deep-hybrid')['median']
    upload_effects.append(f'{label}时模型混合版由 {fmt(baseline)} 提高至 {fmt(mixed)} MiB/s，变化 {(mixed/baseline-1)*100:.2f}%')
para('；'.join(upload_effects)+'。CPU 为多线程累计时间，可能大于墙钟窗口。图表计时从原生程序启动开始，不含启动前推理。部署用 Ubuntu Python 另重复推理 120 次，含加载模型和枚举候选的中位开销为下载 '+fmt(inference['download']['median_ms'])+' ms、上传 '+fmt(inference['upload']['median_ms'])+' ms，不能把它隐含计为零。')
para('混合上传版固定预测线程，普通槽只在已训练的 {3,4,6} 中选择；原在线版同时校准线程，普通槽候选为 {1,2,4,6,8}。因此，本轮比较完整工程方案，尚不是只增加神经网络的纯消融。要评价深层结构本身，还应统一候选和探索预算，与直接查表及线性模型比较。')
para('原在线版在纯做种时仍沿用下载方向的线程奖励，缺少正下载信号，校准会增加计算开销。模型混合版先固定预测线程，再用上传收益调整普通槽。因此，本轮收益应归于启动选参和奖励方向的匹配，不能笼统解释为深层网络本身优于其他算法。')

heading('补充十二 种子接口与下载实验页面')
para('新项目把种子解析、策略选择、任务执行和实验结果分开提供接口。上传种子只解析并返回元数据，不会自动启动传输。接口保留原始 info 字典字节计算 info_hash，同时返回每个文件的全局字节区间。路径越界、重复路径和不合法的编码会被拒绝，避免把不可信元数据直接交给落盘模块。')
figure(a.screenshots/'platform-download.png','新实验平台中的真实文件与切片进度','截图来自加载模型后实际运行的客户端；红色待接收，蓝色已接收，绿色为分片校验通过。')
table('两个主要接口边界',['接口','输入','输出'],[
 ['种子接口','原始 .torrent 文件','info_hash、文件列表、字节范围、分片表'],
 ['下载任务接口','种子编号与策略选择','原生任务状态、切片接收、校验和文件进度'],
 ['实验平台接口','预定义实验类型','独立试验状态、原始结果和日志'],
 ['模型接口','角色与已知场景','配置建议、预测值、适用范围或回退原因']],[3.8,5.2,7.6])
para('界面为每个文件保留独立区域。切片形状按实际字节长度绘制，尾切片明显缩短；接收和校验分别显示，避免把缓存里已有字节误写成文件已完成。异常暂停和继续作用于实际客户端进程，实验任务则不开放暂停，防止人为停顿污染测量。页面的种子解析、动态进度和实验按钮均经实际接口流程检查。')
para('截图中的 16 文件用于功能验收，与 80 文件的性能研究分开。它验证真实接收、校验和暂停继续，不把演示速率并入模型性能统计，也不作为跨载荷泛化的证据。')

heading('补充十三 工程封装 复现与后续研究')
para('策略对象只提出配置或收益先验，执行层负责连接、线程与消息，完整性模块负责 SHA-1、缓存和跨文件写入。神经网络通过明确的先验接口接入，不需要改写已有消息协议。Web 服务仅启动经过校验的参数和预定义实验，不把页面输入拼接为任意 shell 命令。这样可以替换策略而继续复用校验、日志和测试。')
figure(a.screenshots/'platform-experiments.png','实验平台中的线程与槽位结果','页面读取本次实际测量，支持按线程与接收条件筛选。')
code('bash scripts/start_platform.sh\npython3 scripts/run_teacher_study.py\npython3 -m models.train\npython3 experiments/evaluate_models.py --output experiments/data/model-evaluation\npython3 -m unittest discover -s tests -p test_interfaces.py -v')
para(f'本次新增 {new_runs} 轮研究实验，完成 {new_success} 轮。课程基础版、现有在线版和深度学习扩展各有清晰基线，槽位与线程的统计口径分开记录。新 GitHub 项目同时包含源码、模型权重、原始结果、科研绘图脚本、种子接口和实验接口，入口地址为：{a.repo_url}')
para('后续优先开展跨种子、跨机器和公网验证，并延长观察时间，检查 Peer 离场、容量变化和互惠交换下的稳定性。可以进一步从真实历史观测构造连续状态，研究带回放与目标网络的深度强化学习；在此之前，应先扩大独立数据集，并把推理成本、错误推荐与回退成功率纳入评价。当前结果提供可复查的工程证据与有限条件下的配置建议，不提供普遍最佳性的承诺。')

for section in doc.sections:
    for header in [section.header,section.first_page_header,section.even_page_header]:
        for element in list(header._element):header._element.remove(element)
doc.core_properties.title='智能下载与深度学习性能研究'
doc.core_properties.subject='导师问题对应的基线比较 槽位联合实验 深度学习与平台接口'
doc.core_properties.keywords='BitTorrent; ε-greedy; MLP; K; O; T'
a.output.parent.mkdir(exist_ok=True,parents=True);doc.save(a.output)
from format_native_equations import format_report
format_report(a.output,a.output)
print(json.dumps({'report':str(a.output),'new_runs':new_runs,'new_successes':new_success,'figures_total':figure_number},ensure_ascii=False))
