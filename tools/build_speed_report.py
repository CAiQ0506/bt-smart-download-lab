"""Append the verified speed-first experiments; keep all formulae editable OMML."""
import argparse,json,statistics
from pathlib import Path
from docx import Document
from docx.shared import Cm,Pt,RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT,WD_CELL_VERTICAL_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
import format_native_equations as eq

ROOT=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--base',type=Path,default=ROOT/'docs/智能下载研究报告-导师扩展版.docx')
parser.add_argument('--output',type=Path,default=ROOT/'docs/智能下载研究报告-速度优先版.docx')
a=parser.parse_args()
S=json.loads((ROOT/'results/speed-summary.json').read_text('utf-8'))
G=json.loads((ROOT/'results/speed-grants-summary.json').read_text('utf-8'))
ENV=json.loads((ROOT/'results/speed-environment.json').read_text('utf-8'))
doc=Document(a.base);number=31
FIGS=ROOT/'results/figures/speed'

def font(run,size=12,bold=False):
    run.font.name='宋体';run.font.size=Pt(size);run.font.bold=bold;run.font.color.rgb=RGBColor(0,0,0)
    pr=run._element.get_or_add_rPr();f=pr.find(qn('w:rFonts'))
    if f is None:f=OxmlElement('w:rFonts');pr.insert(0,f)
    for k in ['ascii','hAnsi','eastAsia','cs']:f.set(qn('w:'+k),'宋体')
    for k in list(f.attrib):
        if k.split('}')[-1].endswith('Theme'):f.attrib.pop(k)

def para(text,size=12,center=False,bold=False):
    p=doc.add_paragraph();p.paragraph_format.line_spacing=Pt(17 if size==12 else size*1.2)
    p.paragraph_format.space_before=Pt(0);p.paragraph_format.space_after=Pt(3)
    p.paragraph_format.first_line_indent=Pt(0 if center or size!=12 else 24)
    if center:p.alignment=WD_ALIGN_PARAGRAPH.CENTER
    font(p.add_run(str(text)),size,bold);return p

def heading(text):
    p=doc.add_paragraph(style='Heading 1');p.paragraph_format.page_break_before=True
    p.paragraph_format.space_before=Pt(0);p.paragraph_format.space_after=Pt(10)
    p.paragraph_format.keep_with_next=True;p.paragraph_format.first_line_indent=Pt(0)
    p.paragraph_format.line_spacing=1.2;font(p.add_run(text),15,True)

def figure(prefix,caption,note):
    global number
    path=next(FIGS.glob(prefix+'-*.png'));number+=1
    p=doc.add_paragraph();p.alignment=WD_ALIGN_PARAGRAPH.CENTER;p.paragraph_format.line_spacing=1
    p.paragraph_format.space_before=Pt(3);p.paragraph_format.space_after=Pt(1);p.paragraph_format.keep_with_next=True
    p.add_run().add_picture(str(path),width=Cm(16.6))
    caption_p=para(f'图 {number}　{caption}',10.5,True);caption_p.paragraph_format.keep_with_next=True
    para('注：'+note,10.5)

def screenshot(name,caption,note):
    global number
    number+=1;p=doc.add_paragraph();p.alignment=WD_ALIGN_PARAGRAPH.CENTER;p.paragraph_format.line_spacing=1
    p.paragraph_format.keep_with_next=True;p.add_run().add_picture(str(ROOT/'docs/assets'/name),width=Cm(15.0))
    p=para(f'图 {number}　{caption}',10.5,True);p.paragraph_format.keep_with_next=True;para('注：'+note,10.5)

def table(title,headers,rows,widths):
    p=para(title,10.5,True);p.paragraph_format.keep_with_next=True
    t=doc.add_table(rows=1,cols=len(headers));t.alignment=WD_TABLE_ALIGNMENT.CENTER;t.autofit=False
    for c,w in zip(t.columns,widths):c.width=Cm(w)
    for i,values in enumerate([headers,*rows]):
        cells=t.rows[0].cells if i==0 else t.add_row().cells
        for cell,value,w in zip(cells,values,widths):
            cell.width=Cm(w);cell.text=str(value);cell.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER
            pr=cell._tc.get_or_add_tcPr();borders=OxmlElement('w:tcBorders')
            for side in ['top','bottom','left','right']:
                e=OxmlElement('w:'+side);e.set(qn('w:val'),'single' if (side=='top' and i==0) or (side=='bottom' and (i==0 or i==len(rows))) else 'nil')
                e.set(qn('w:color'),'000000');e.set(qn('w:sz'),'7');borders.append(e)
            pr.append(borders);m=OxmlElement('w:tcMar')
            for side,value in [('top',60),('bottom',60),('left',55),('right',55)]:
                e=OxmlElement('w:'+side);e.set(qn('w:w'),str(value));e.set(qn('w:type'),'dxa');m.append(e)
            pr.append(m)
            for p in cell.paragraphs:
                p.paragraph_format.first_line_indent=Pt(0);p.paragraph_format.space_after=Pt(0);p.paragraph_format.line_spacing=Pt(12.5)
                p.alignment=WD_ALIGN_PARAGRAPH.LEFT if len(headers)>4 or cell is cells[0] else WD_ALIGN_PARAGRAPH.CENTER
                for r in p.runs:font(r,10.5,i==0)
        trpr=t.rows[i]._tr.get_or_add_trPr();trpr.append(OxmlElement('w:cantSplit'))
        if i==0:trpr.append(OxmlElement('w:tblHeader'))

def equation(parts,index):
    p=doc.add_paragraph();p._p.getparent().replace(p._p,eq.equation_paragraph(parts,index))

def code(text):
    p=para(text,10.5);p.paragraph_format.first_line_indent=Pt(0);p.paragraph_format.line_spacing=Pt(12.5)

def fmt(value):return '未完成' if value is None else f'{value:.3f}'
def main_value(s,v,key='seconds'):
    z=S['main'][s][v].get(key);return z['median'] if z else None
def label(v):return {'course-12':'课程12线程','balanced':'原在线均衡','deep-balanced':'原深度学习','speed-conservative':'新内核低并发','speed-max':'新内核固定快档','speed-auto':'速度优先自动'}[v]
def describe(s):
    old=main_value(s,'balanced');new=main_value(s,'speed-auto');fixed=main_value(s,'speed-max')
    if old is None:return f'该场景中，原在线版未形成可用于成功耗时统计的完整运行，自动版中位数为 {fmt(new)} 秒，固定快档为 {fmt(fixed)} 秒。'
    change=(new/old-1)*100
    return f'原在线版中位数 {fmt(old)} 秒，速度优先自动版 {fmt(new)} 秒，耗时'+('增加' if change>=0 else '降低')+f' {abs(change):.2f}%；同一新内核固定快档为 {fmt(fixed)} 秒。'

new_runs=S['formal_trials']+G['runs'];new_good=sum(p['successes'] for p in S['parts'].values())+G['successes']
for index,text in {
    3:'本研究以内容正确和文件完整为前提，将下载速度置于资源节约之前。围绕课程 BitTorrent 客户端，先完成连接与线程解耦、优先级映射和在线参数学习，再比较神经网络辅助选参。本轮根据导师要求，增加以实际校验吞吐为奖励的速度优先控制器，联合调整下载来源、普通上传授权、工作线程、块流水线与切片窗口，独立记录选择策略和实际活动数量。',
    4:f'前期保留 129 轮实验及新增 285 轮模型与接口研究。本轮速度研究新增 {new_runs} 轮，完整完成 {new_good} 轮，失败轮次保留且不计为成功耗时。前期资源折中作为基线，速度阶段的方法、单因素扫描、控制轨迹和适用条件置于后续章节；两阶段不同网络模型的绝对速度不直接合并。',
    8:'前期改动采用 ε-greedy、EWMA 和有约束的分层贪心。速度阶段进一步引入高吞吐候选的UCB启发式、多块跨边界流水线，以及合法Choke等待、在途消息接收和上传读缓存分离。不同机制分别解决目标、等待和完整性问题，跨内核收益不笼统归因于机器学习。',
    9:'报告按历史阶段保留方法与结果，新增速度研究按完整下载耗时与完成率评价。资源消耗作为次要指标展示，不再以接近峰值时优先节约线程作为当前目标。所有图保留实际轮次，中位数与最小至最大范围均限定在对应测试条件，不作普遍最佳性的承诺。',
    5:'表 1　前期研究的主要结果',10:'表 2　前期改动与可验证目标'}.items():
    p=doc.paragraphs[index];p.clear();font(p.add_run(text),10.5 if index in [5,10] else 12)

heading('速度优先一 目标改变与控制边界')
para('导师要求首先尽快完成下载。这里把所有目标文件通过分片 SHA-1 校验并正确落盘作为不可放宽的前提，再比较完整任务耗时。只看瞬时接收峰值，会把缓存中的未校验数据、失败前的高速阶段和最后几个慢块隐藏掉。因此，最终排名使用同一份载荷从进程启动到正常结束的总时间，在线奖励使用真实校验字节的增长率。')
equation(eq.expression('G',eq.r(' = ',True),eq.fraction(eq.expression(eq.sub('B','v')),eq.expression(eq.sup(eq.r('2',True),eq.r('20',True)),'Δt')),
                       eq.r('  (MiB/s)',True)),9)
para('式（9）中，分子是通过校验的有效字节数，观察时间按秒计。CPU和内存仍测量，但作为达到该速度所支付的代价，而不是让控制器降低速率来换取资源节约。客户端仍受缓存总量、消息边界和线程安全约束；这些约束保证程序可运行，不能被解释为速度目标中的资源惩罚项。')
table('控制量的含义与本轮处理',['控制量','实际含义','速度阶段的处理'],[
    ['普通非阻塞名额','本机允许哪些Peer向本机下载','初值与优化值分开记录，按下载收益反馈选参'],
    ['优化后的普通名额','同一普通槽变量调整后的值','不是第二种独立槽，也不是乐观槽'],
    ['活动下载来源','本机从哪些已获远端授权的连接请求','限制新块分配，已有请求正常收齐'],
    ['工作线程','执行套接字I/O的原生工作者','与连接数解耦，记录目标与实际线程'],
    ['块与切片上限','已分配块与待完成请求预算','跨块流水线，收缩时先排空已有工作'],
    ['块与切片策略','选择下一个块与块内请求顺序','稀缺性保护、短块完成、连续或交错请求']],[3.3,5.3,8.0])
para('普通非阻塞控制的是本机上传授权，并不能命令远端向本机解除阻塞。完整种子只向本机供数时，本机普通槽即使改变，实际上传授权仍可能为零。只有存在互惠交换时，授权选择才有机会经由对端反馈影响本机下载。为验证这一点，本轮同时设置只供数与实际双向传输两类条件。')
para('前期达到峰值95%或98%后选择较小配置的规则继续保留为对照。它适合资源预算明确的任务，却不等于最快完成下载。新阶段的在线比较不再采用这一平台门槛；若较多线程取得更高实际吞吐，即使资源消耗增加，也可以被选中。完整性失败仍优先判为失败，不以较短退出时间获得速度排名。')
para('实验据此检验三个可区分的假设：如果等待来自请求交叠不足，扩大块与切片窗口应减少空档；如果瓶颈已经是外部供数能力，提高本机并发可能不再缩短任务；如果互惠状态处理有误，则应先恢复正确完成，再比较速度。每一类判断都需要对应对照，不能只改变目标名称后沿用旧结论。')
para('本轮按问题组织201轮正式运行：主比较90轮、线程和切片扫描54轮、机制对照27轮、普通名额与切片顺序对照30轮。主负载包含128个文件，最后一组另用32文件负载。两种载荷各自固定输入和校验条件，分别回答整体改进与参数独立作用。每次运行从新目录开始，不借用前一轮的位图或已下载文件；开发预实验和界面演示另行保存，不混入正式统计。')
para('这里的“最快”限定为所列候选和本次条件下的实测完整耗时。网络供数规则、机器负载和输入大小改变后，都可能出现新的最低点。报告同时保留中位数、全部原始点、范围与失败数，让速度优势有可核对的边界，而不是只展示一个最有利的峰值。')

heading('速度优先二 联合快档与在线反馈')
para('控制器从高并发配置开始，以缩短冷启动时低窗口造成的等待，再在四个较有竞争力的联合配置之间比较。每个配置同时包含来源上限、线程、块预算、切片预算及普通名额，因此它是有限动作集合上的联合选择，而非逐个整数参数的全局搜索。低并发档另行作为机制对照，避免短任务必须先支付完整的慢档校准。')
table('实际在线联合候选 上限会受已发现Peer和在途状态约束',['编号','来源','线程','块','切片','普通槽','切片顺序'],[
    [2,12,8,32,256,8,'连续'],[3,16,12,48,512,12,'交错'],[4,24,16,48,512,16,'连续'],[5,12,4,32,256,12,'连续']],[1.2,1.8,1.8,1.8,2.1,2.1,5.8])
para('候选4用于启动；若只发现16个Peer，其有效来源上限就裁剪为16。每个观测窗口结束后，用本窗口新增校验字节与实际持续时间得到奖励。首次观测直接赋值，后续使用指数加权更新，以提高对速率变化的响应。式（10）的收益单位为字节每秒，与前文用于展示的MiB每秒只差固定换算系数。')
equation(eq.expression(eq.sub('V','n+1'),eq.delimit(eq.expression('a')),eq.r(' = 0.6 ',True),eq.sub('V','n'),eq.delimit(eq.expression('a')),
                       eq.r(' + 0.4 ',True),eq.sub('g','n'),eq.delimit(eq.expression('a'))),10)
radical=eq.node('m:rad',eq.node('m:radPr',eq.node('m:degHide',val='1'),eq.control()),eq.node('m:deg'),eq.node('m:e',
        eq.fraction(eq.expression(eq.function('ln',eq.expression('n',eq.r('+1',True)))),eq.expression(eq.sub('N','n'),eq.delimit(eq.expression('a'))))))
equation(eq.expression(eq.sub('U','n'),eq.delimit(eq.expression('a')),eq.r(' = ',True),eq.sub('V','n'),eq.delimit(eq.expression('a')),
         eq.r(' + 0.08 ',True),eq.sub('g','max'),radical),11)
para('式（11）在收益估计上加入探索奖励。观测次数较少的动作得到较大的附加量；尺度取当前候选收益最大值且至少为每秒1字节。代码借用了UCB置信上界的思想，但均值采用EWMA、计数没有折扣，不能直接套用标准折扣UCB的理论保证。系数0.08与0.8秒窗口是本轮工程参数，不是证明过的普遍最优常数。')
para('奖励方向与任务目标保持一致：本轮按本机校验下载吞吐比较配置，不再在下载任务中用上传量代替下载收益。上传量仍单独记录，用于检查互惠是否真实发生。参数改变后已有请求会继续排空，前后窗口有队列残留，因此在线奖励是可修正的短窗口估计；对最终效果的判断仍回到独立的完整任务耗时。')
code('double reward=fmax(0,p->verified_bytes-p->arm_verified)/span;\np->arm_samples[old]++;p->decisions++;\nif(ucb>best){best=ucb;next=k;}\np->arm=next;apply_arm(p,next);\np->arm_next=now+smart_config.thread_epoch;')
para('以上为控制模块节选。收益来自已完成校验的累计字节，动作交给统一配置入口执行，观测与执行边界分别保留时间戳。固定快档模式关闭在线更新，因而可以在同一新内核中衡量探索本身的代价。日志记录的最后一次选择只描述末段状态，不能用它替代整轮下载期间实际使用过的配置。')
para('联合动作便于控制探索次数，但带来归因限制：某档收益提高，不能立即判断是线程、来源、普通名额还是请求窗口产生作用。旧动作留下的部分块也可能在新动作窗口才完成校验。控制器当前没有消除这种延迟回报，因此UCB得分只用于下一次调度的比较，不作为每个参数独立效应的估计。后续单因素实验与完整耗时对照，正是用来检查这种短窗口判断是否转化为真实收益。')

heading('速度优先三 多块流水线与互惠正确性')
para('旧智能内核在同一个Peer上同时持有一个块。即使连接数和线程数足够，块完成、校验、释放所有权、再选择下一块之间仍会出现空档。新内核将来源与块作业分开，一个连接可保留多个块作业，在全局切片预算内跨块补充请求。切片仍以真实长度构造，尾部113字节不会为凑满显示分组而扩大。')
screenshot('speed-live.png','速度优先版本的实际下载与控制状态','真实客户端运行截图；任务演示用于接口验收，不将其动画或暂停时间计入性能研究。')
table('为完成流水线而同时落实的边界',['问题','新执行层的处理'],[
    ['对端合法Choke等待','保留连接与已有作业，暂停期间不判为传输失活'],
    ['暂停前请求仍在途中','按请求表核对数据，继续校验已请求的有效载荷'],
    ['上传读取占用接收缓存','只对已校验块做定位读，不挤掉未完成下载块'],
    ['多块连接离场','释放该连接全部作业与缓存，其他Peer的部分块保留']],[4.4,12.2])
para('预实验中的互惠传输暴露了跨模块问题：发送方合法阻塞之后，之前的TCP载荷仍可能到达。直接丢弃它会让请求表、已收切片和缓存内容失去一致性；把阻塞等待当作网络失活，又会过早关闭有用来源。修复首先保证状态转换正确，再讨论速度收益。旧版保持冻结，因此跨版本比较包含这些执行层改动，不能只归功于控制器。')
para('速度优先也不能越过完整性边界。只有已有合法请求的载荷才进入接收缓存；整个块通过SHA-1校验、跨文件写入成功后才标记为完成。上传定位读使用已校验位图，并核对真实文件边界。多线程由互斥状态区保护共享表，同一套接字在一个I/O轮次中只有一个工作者，避免两个线程同时修改同一个收发缓冲。')

heading('速度优先四 五类条件的完整任务比较')
para('主实验使用同一128文件载荷，大小64 MiB加113字节、共257个校验块。六种方法在五类网络条件下各运行三次，随机打乱顺序。每轮采用真实HTTP Tracker与TCP Peer；网络延迟和发送预算由软件控制，传播等待允许与后续请求重叠。它是可复查的受控协议实验，不等同于公网测速。')
figure('01','下载速度优先与前期方法的完整耗时','柱为成功轮次中位数，点为全部成功实测，误差线为最小至最大值；未完成单独标注。')
table('完整下载耗时中位数 单位秒',['方法','低延迟','80毫秒','少来源高延迟','交换快慢'],[
    [label(v),*[fmt(main_value(s,v)) for s in ['lan','latency','few-highrtt','changing']]]
    for v in ['course-12','balanced','deep-balanced','speed-conservative','speed-max','speed-auto']],[4.2,3.0,3.0,3.4,3.0])
para('少供数端条件中，16个已发现Peer只有4个允许本机下载，往返延迟为200毫秒。'+describe('few-highrtt')+' 多块管线在这种条件下能减少请求与校验边界的等待；增加本机普通上传名额本身不会让其余供数端解除阻塞。')
para('旧神经网络模型保持冻结，启动前推理不计入原生传输时间。本轮网络模型与训练阶段不同，结果仅评价旧模型迁移表现，不据此宣称已验证新训练模型的泛化能力。')

heading('速度优先五 互惠条件与失败的含义')
para('互惠条件使用部分位图。各对端在一秒引导阶段后，只有在本机允许其请求并实际收到正确上传载荷时才继续授权本机下载。这样可以观察普通上传名额通过双向交换影响下载的路径，而不是把上传槽当成下载连接数。对端收到的内容直接与源数据比较，日志同时保留两个方向的有效字节。')
figure('02','实际互惠下载与五类条件的完成轮次','无成功完成的组不分配下载时间；终止或超时的退出时间保留在原始记录中。')
table('互惠任务完成情况',['方法','完整完成','成功耗时中位数'],[
    [label(v),f"{S['main']['reciprocal'][v]['successes']} / {S['main']['reciprocal'][v]['runs']}",fmt(main_value('reciprocal',v))]
    for v in ['course-12','balanced','deep-balanced','speed-conservative','speed-max','speed-auto']],[6.0,4.0,6.6])
para(describe('reciprocal')+' 是否能完成优先于对成功轮次排序。旧版在阻塞、在途消息及缓存状态上出现的问题，会表现为连接过早消失、缺块或停滞，不能把提前失败的退出时间理解成更快。')
para('本轮统一规定连续15秒没有新校验块时终止停滞任务，另设70秒总时限。规则适用于所有方法，未完成记录均保留。慢但持续完成校验的运行不会因瞬时速率较低而被删掉；无完整结果的组也不外推一个假定下载速度。完成率和完整耗时并列报告，避免只选择成功样本掩盖可靠性差异。')
para('新内核低并发配置也能在这一条件完成，说明完整性修复具有独立作用。固定快档和自动控制器共用同一执行层，二者的局部差异才更接近数量决策与探索代价。将这两类比较分开，有助于说明哪些收益来自程序修通，哪些来自在线选择，避免使用一个笼统的“智能算法提升”掩盖不同原因。')

heading('速度优先六 实时反馈与实际活动数量')
para('实时调参必须同时给出控制目标与执行结果。目标来源上限为12，并不说明12个Peer都在有效传输；线程目标改变时，旧工作者还需要退出，新工作者也需要启动。图中以不同线型显示这些量，避免把配置文件中的数字直接当成真实并发。轨迹选择三轮完整耗时居中的一次，不以一条最漂亮的曲线代表全部运行。')
figure('04','真实速度反馈 来源与线程的动态变化','单轮实测轨迹；速率按不重叠0.5秒区间对已记录估计值取算术均值，参数使用原始阶梯。')
para('少供数端条件中，来源上限变化仍不能突破远端只允许四条连接的限制。线程变化控制执行资源，块与切片预算控制可交叠的工作，两者各自有作用。只看到线程数增加不能推出加速；只有实际增加校验吞吐或缩短完整耗时，才与本轮目标一致。接收和校验之间也可能存在短暂错位，完整任务的最终字节数仍须一致。')
para('观测窗口越短，反馈越快，但批量校验和线程切换更容易使相邻窗口有噪声。窗口越长，又可能在任务已结束或速率已变化后才完成比较。本轮将窗口固定为0.8秒，没有在看到某一组结果后单独缩短有利方法的窗口。日志保留每次动作、窗口收益与下一档，便于追查一次选择由什么观测引起。')
para('现阶段的控制器覆盖四个联合快档，并未遍历所有参数整数值。单线程与双线程另行扫描，不能把其离线结果伪装成在线控制器曾经尝试过。用户选择固定线程时，其他数量仍可反馈调整；真正运行了哪些动作以日志为准。实时变化本身不是优化成功的证明，最终仍比较完成率与完整任务耗时。')
para('所有来源共享8 MiB/s预算。低延迟往返3 ms、延迟组80 ms、少来源组200 ms；这三组每端1.4 MiB/s，少来源组仅4端授权。交换快慢组往返45 ms，在第4秒交换两半来源的2与0.2 MiB/s容量；稀缺离场唯一来源另限0.8 MiB/s。共享预算下64 MiB纯传输约需8秒，低延迟8.224秒已接近此量级。估算未计握手、等待与退出，不能据此证明全局最优或要求所有场景8秒完成。')

heading('速度优先七 块切片窗口与名额的关系')
para('数据块用于校验与所有权管理，切片用于消息请求；一个活动块可以有多个待完成切片，一个连接又可以持有多个块。全局切片预算限制尚未收齐的请求，包含已排队待发送的消息，因此它不是操作系统线程数或TCP连接数。分配窗口时还会检查当前真正获远端授权的来源数，避免把大量被阻塞连接当成可服务来源分摊预算。')
figure('05','块 切片与普通名额的真实控制状态','数量下降时先收齐已有请求，所以实际量可能在短时间内高于新目标；硬上限继续有效。')
table('目标值与观测值应分别解释',['记录量','本轮含义'],[
    ['活动块','尚未通过校验且已分配所有权的块'],['待完成切片','已生成请求但尚未收齐的切片'],
    ['普通名额初值与优化值','同一普通上传授权量的前后值'],['实际授权','当前未被本机Choke的感兴趣Peer总数，含乐观名额']],[5.3,11.3])
para('图中采用真实互惠场景中耗时居中的一轮，普通名额随联合配置变化，实际上传授权还受感兴趣来源数量和一个额外乐观名额约束。普通名额变化不能命令远端解除阻塞，也不能仅凭联合配置的耗时推导它的独立贡献。后续固定其他参数、单独改变普通名额，检验这一因果关系，避免把最初的四加一当成必须遵循的恒定答案。')
para('块上限由接收缓存预算进一步约束，最多保留12 MiB的活动接收块，给既有结构保留边界余量。这个限制是程序可安全执行的硬约束，新的奖励中没有因线程或缓存较多而扣分。更大的窗口也可能将较多数据预先排给随后变慢的来源，因此它既可能填补高延迟空档，也可能增加速率切换后的排空时间，需要由对照实验判断。')
para('唯一持有必需块的来源可以得到常规来源目标之外的调度机会，避免为了遵守数量目标而失去完整下载的可能性。这一例外与缩小预算时排空旧作业一样，都在实际计数中体现，不能通过只显示目标值将其隐藏。')

heading('速度优先八 线程与切片窗口的独立扫描')
para('在线配置把多个量一起改变，不能据此认定是其中某一个参数单独造成提速。因此，线程扫描固定相同新内核与高并发流水线，只改变线程档位；切片扫描固定线程和块预算，只改变全局待完成请求上限。各档三轮，选择完整耗时中位数最低者作为本次已测候选，而不再以接近峰值时资源最少者代替速度最快者。')
figure('06','速度目标下的线程数量扫描','六个工作线程档位；点为原始轮次，误差线为最小至最大值，纵轴从零起始。')
thread_winners={}
for scene,rows in S['threads'].items():
    eligible=[r for r in rows if r['successes']==r['runs'] and r['seconds']]
    thread_winners[scene]=min(eligible,key=lambda r:r['seconds']['median']) if eligible else None
para('低延迟条件下，已测最低中位耗时对应 '+str(thread_winners['lan']['T'])+' 个线程；少来源高延迟条件下对应 '+str(thread_winners['few-highrtt']['T'])+' 个线程。这个结论限定于本机和所列档位。较小差异仍需结合全部轮次范围判断，不能把最后一位小数、短窗口最高点或更大的线程数字本身当成最优性证据。')
table('线程扫描中耗时中位数最低的已测候选',['条件','线程','中位耗时秒','三轮范围秒'],[
    [name,str(thread_winners[s]['T']),fmt(thread_winners[s]['seconds']['median']),
     fmt(thread_winners[s]['seconds']['minimum'])+' 至 '+fmt(thread_winners[s]['seconds']['maximum'])]
    for s,name in [('lan','低延迟'),('few-highrtt','少来源高延迟')]],[4.5,2.1,4.0,6.0])
para('线程用于执行I/O，连接在网络等待时不需要一直独占一个工作者。少量线程也可能轮转服务足够多的连接；相反，更多线程同时进入共享状态区时，仍需依次处理位图、缓存和校验提交。因此，下载来源的并发能力与原生工作者数不能按同一个数设置，执行层是否存在空闲才是增加线程有无作用的关键证据。')
para('当前扫描保留单线程和双线程，而在线联合快档只包含4、8、12、16个线程。这是本轮实现的搜索边界。离线更小线程若获得较低耗时，说明后续应将高流水线配合少线程的动作加入在线集合，并在新的独立运行中验证。不能把这一缺口解释为已经完成所有线程配置的自动最优选择。')
para('低延迟六档耗时接近，说明此时增加工作者没有换来同等幅度的传输收益。高延迟条件下，4与8线程的中位数也十分接近，不能把微小差异解读为4线程在所有机器上都最佳。更关键的是，固定高流水线后，单线程仍能完成多连接传输；因此主比较中接近一半的耗时下降，不应全部写成“多线程加速”。它主要回答请求结构能否持续填充等待，线程扫描则检查执行资源是否仍不足。')

heading('速度优先九 切片窗口与网络等待')
para('切片扫描把线程固定为8、活动块上限固定为32，只改变全局待完成请求预算。因为本场景只有四条远端授权来源，预算必须在真正可用的连接之间分配。图左比较完整任务耗时，图右核对程序实际维持了多少待完成请求，分别回答参数是否生效以及生效后是否加速。')
figure('07','切片预算与实际待完成请求峰值','线程固定8、块上限32，六个切片档位；目标上限与实际请求数分别报告。')
para('窗口过小会使请求与响应等待无法充分交叠；窗口扩大到足以覆盖当前往返等待后，瓶颈可能转为源端容量或处理能力。再扩大预算不保证继续提速。图中的待完成峰值直接来自原生状态，不以配置上限替代观测值。任务接近结束时，剩余数据不足以填满窗口属于正常现象，不应人为制造满载曲线。')
table('相同线程与块预算下的切片数量扫描',['切片上限','完成轮次','完整耗时中位数秒'],[
    [r['S'],str(r['successes'])+' / '+str(r['runs']),fmt(r['seconds']['median'] if r['seconds'] else None)]
    for r in S['slices']],[4.5,4.5,7.6])
para('扩大切片上限会增加排队和缓存中的未完成工作。接收速率短时变高，可能只是把更多字节放入尚未校验的块；只有这些块能够持续完成，才会转化为任务耗时的改善。另一方面，按逐个切片等待响应会浪费往返时间。本轮通过两个方向的对照，将必要的请求交叠与无条件增加积压区分开来。')
para('可以用带宽与往返等待的乘积作量级检查：如果希望在200毫秒等待条件下维持每秒4 MiB，需要大约0.8 MiB的请求交叠量，折合约52个16 KiB切片。这只是忽略协议、排队和校验开销的近似，不是最佳窗口公式。实测从32片扩大到64片时出现明显改善，之后收益逐步减小，与等待得到覆盖的解释相符；128片至512片的细微差异仍需要更多重复，不能据末位小数认定512片永久最佳。')

heading('速度优先十 流水线与选择策略的作用')
para('机制对照保持相同的新执行层，分别限制每个Peer只有一个块、降低切片预算，或改变块选择顺序。每端单块限制也会限制可实现的切片在途量，因此不能将两种消融的差值相加后称为独立收益。稀缺离场场景则让唯一持有四个块的来源在两秒后离开，检验选块策略能否在失去来源前取得必需内容。')
figure('08','跨块流水线与稀缺来源离场对照','顺序与稀缺策略使用同一固定快档；自动版还包含联合调参，属于完整方案参考。')
para('稀缺优先解决的是完成所需数据是否仍可获得，短块优先解决的是合法候选中哪些块更快形成校验结果。两者需要按可用性条件选择，而非宣称某一种顺序始终最快。少来源场景检验流水线能否填补等待，离场场景检验缺块风险；用不同任务分别核对机制，可以减少只靠一个吞吐数字解释全部改动的问题。')
table('同一新执行层下的机制与选择策略对照',['场景','配置或策略','完成轮次','中位耗时秒'],[
    [('少来源高延迟' if s=='few-highrtt' else '稀缺来源离场'),
     {'one-block-per-peer':'每端仅一个块','small-window':'仅32个待完成片','speed-max':'固定快档',
      'sequential':'顺序选块','rarest':'稀缺优先','speed-auto':'自动策略'}[v],
     str(g['successes'])+' / '+str(g['runs']),fmt(g['seconds']['median'] if g['seconds'] else None)]
    for s,variants in [('few-highrtt',['one-block-per-peer','small-window','speed-max']),
                       ('rare-leave',['sequential','rarest','speed-auto'])]
    for v in variants for g in [S['ablation'][s][v]]],[4.0,5.0,3.3,4.3])
para('顺序与稀缺策略的其他参数保持一致，因而可以更有针对性地观察选块顺序。自动版同时调整多个数量，它与固定策略的比较仍属于整体工程比较，不能把全部差异解释成一个排序规则的贡献。单块与小窗口两个限制相互关联，报告没有把它们的耗时差简单相加成一个总加速比。')
rare_good=sum(g['successes'] for g in S['ablation']['rare-leave'].values())
para(f'本次稀缺离场压力测试共9轮，仅有 {rare_good} 轮完整完成。两秒离场期限与共享带宽共同限制了唯一来源的传输，单纯优先选中稀缺块并不保证及时收齐。当前实现没有为稀缺来源预留独立传输预算，也没有离场时间预测；该失败暴露了可用性保护与带宽调度之间的缺口，不能据此宣称稀缺优先已经保证完整性。后续应将预计离场时间、剩余必需字节和可达速率共同纳入期限调度，并用独立实验验证。')

heading('速度优先十一 普通名额与切片顺序的单因素检验')
para('联合配置能展示整体效果，却难以把普通上传名额的影响与线程、窗口分开。本组使用新的32文件载荷，固定相同新内核和其余参数，仅改变普通槽；另一组在高延迟条件下只改变连续或交错请求顺序。所有方法都在各自同一载荷上比较，保留完整运行和实际双向载荷。')
figure('10','普通名额与切片顺序的单因素实测','这一组使用独立32文件、16 MiB加113字节载荷；绝对耗时不与128文件主实验混算。')
bestk=G['best_K']
para('普通槽扫描固定线程、下载来源、块、切片和一个额外乐观名额，仅改变普通槽数量。'+
     (f'在每轮均完整完成的档位中，普通名额 {bestk} 的成功耗时中位数最低。' if bestk is not None else '本次尚无每轮均完整完成的普通名额档位，因而不输出速度最佳数量。')+
     '这给出的是当前互惠规则与候选集合中的实测结果，不是把四加一改写成另一个永久常量。切片顺序另行比较，若差异与轮次波动相当，则保留“不足以确认优劣”的判断。')
table('其他参数固定时普通槽的实测结果',['普通槽','完成轮次','耗时中位数秒','有效上传MiB'],[
    [r['value'],str(r['successes'])+' / '+str(r['runs']),fmt(r['seconds']['median'] if r['seconds'] else None),
     fmt(r['upload_bytes']['median']/1048576 if r['upload_bytes'] else None)] for r in G['K']],[3.3,3.7,4.8,4.8])
para('普通槽为零时仍保留一个乐观名额，因此它并不是禁止全部上传。表中上传量来自对端实际收到并比对过的内容，不能用本机已生成消息的字节数代替。只供数场景没有这种互惠路径，本组结论也就不能直接套用到任意公网或所有完整种子。')

heading('速度优先十二 资源代价与已经暴露的瓶颈')
para('改变目标不意味着停止记录资源。相反，应明确说明为提高下载速度增加了多少工作者、缓存占用与CPU时间，并检查这些成本是否换来实际收益。资源图选取全部方法均完成的同一低延迟负载，避免把失败任务较早退出产生的低消耗与完整下载的消耗并列后得出错误效率结论。')
figure('03','下载速度优先配置的资源代价','CPU为原生进程各线程累计时间；内存取运行期间采样的VmHWM，不含网络模拟器进程。')
table('同一低延迟负载的次要资源指标',['方法','累计CPU秒','峰值RSS MiB'],[
    [label(v),fmt(main_value('lan',v,'cpu_seconds')),fmt(main_value('lan',v,'peak_rss_mib'))]
    for v in ['course-12','balanced','deep-balanced','speed-conservative','speed-max','speed-auto']],[6.0,5.0,5.6])
para('低延迟下，'+describe('lan')+' 本轮没有证明新增控制器在这个条件更快。链路预算已被较好利用时，更多线程与更大窗口不能凭空增加外部供数能力。这个结果说明资源门槛并非所有差异的唯一原因，也提醒我们将最终工程提升与在线决策的边际提升分开评价。')
para('中途交换快慢时，'+describe('changing')+' 大窗口让更多尚未校验的数据预先归属某个来源，来源变慢后仍需排空；数量控制器不能立即把这些部分块无损迁给其他Peer。后续应测量每端积压与预计完成时间，再研究转移未发送请求或受限尾部抢救，不能仅靠提高并发上限掩盖这一瓶颈。')
para('本轮只有三次独立重复，特别小的速度差异没有经过充分显著性检验。图表展示原始点和范围，主要用于检查量级、稳定性与机制是否吻合。速度目标允许接受较高资源消耗，但不应把高资源本身当作高性能，也不应为了让结论统一而隐藏低延迟无优势或切换场景变慢的结果。')

heading('速度优先十三 可视化接口与复演方法')
para('实验平台增加速度优先策略，下载任务直接启动原生程序。界面读取客户端输出的控制状态，展示活动来源、线程、块、切片，以及普通名额初值与调整后的值。显示的目标值和实际值分开，不用前端定时器生成调参结果。文件仍单独展示红蓝绿切片，只有经过校验的区域进入完成状态。')
screenshot('speed-results.png','实验平台中的完整下载对比与实测表格','界面读取本轮原始结果，可按网络条件查看全部方法和完成轮次。')
table('速度优先相关接口',['接口','实际行为'],[
    ['上传种子','校验并解析元数据，不自动启动下载'],['启动速度任务','选择speed，启动原生客户端并接收真实进度'],
    ['读取任务状态','返回速度控制状态和文件校验结果'],['运行速度验收','启动真实小载荷协议对照，任务独占测量资源']],[4.3,12.3])
code('bash scripts/start_platform.sh\npython3 scripts/run_speed_study.py --output-base runtime/reproduction\npython3 experiments/speed_grants.py --output runtime/grants-reproduction')
para('正式实验按阶段串行运行，绘图和浏览器验收安排在测量间隔或全部任务结束后。每轮保留完整命令、二进制摘要、来源载荷、校验事件与控制轨迹，原始数据随工程交付。复演必须使用新目录，防止把已有文件或旧位图当作新一轮下载。测试载荷可由固定随机种子重建，不需要把大体积内容与编译产物上传。')

heading('速度优先十四 总结与后续验证')
para(f'本轮新增 {new_runs} 轮真实协议实验，完整完成 {new_good} 轮。工作首先改变目标函数，再改变能产生请求交叠的执行结构，并用独立对照检查普通名额、线程、块、切片及选择策略的实际作用。新的实时面板让数量变化可见，文件摘要与分片校验则保证速度统计建立在正确内容上，二者各自提供不同证据。')
figure('09','三轮运行中联合配置选择的差异','每条轨迹来自独立实测；编号表示配置身份，不表示速度排名。')
table('本轮可以支持的结论',['问题','结论'],[
    ['速度优先是否有效','少来源高延迟下明显减少完整耗时，互惠完整性得到改善'],
    ['自动调参是否始终最快','不是；固定快档在部分条件更快，探索与排空有代价'],
    ['所有数量是否已经全局最佳','不是；在线四个联合快档与离线有限网格具有边界'],
    ['下一步最该解决什么','速率切换后的积压与尾部完成时间，而非继续无条件加大窗口']],[5.3,11.3])
para('动态控制的价值应由整轮结果证明，而不是由参数变动次数证明。'+describe('reciprocal')+' 即使目标已经设为速度优先，有限样本、反馈噪声和探索也可能使自动策略落后于预先知道的好配置。工程使用时应保留固定快档作为可复查的对照，不能把复杂控制器默认命名为“最优”。')
para('后续优先比较低开销的探测门控与按来源预计完成时间分配作业，在同一新内核中做纯机制对照。若增加深度学习，应重新构造包含窗口、积压与来源变化的输入，并使用新的独立载荷验收；旧模型并未观察这些变量，不能直接宣称它已经解决新的调度目标。研究应继续保留失败、资源成本与不利场景，让每次改动都能说明适用条件。')
para('本机CPU为 '+ENV['cpu_model']+'，系统可见逻辑处理器数为 '+str(ENV['cpu_count'])+'。线程扫描描述的是这台机器及本次负载，不能直接复制成其他电脑的永久默认值。真实公网还包含发现、互惠、拥塞与磁盘竞争等条件，本轮受控性能结果不能代替公网独立验收。')

for section in doc.sections:
    for header in [section.header,section.first_page_header,section.even_page_header]:
        for element in list(header._element):header._element.remove(element)
doc.core_properties.title='智能下载与下载速度优先实验研究'
doc.core_properties.subject='速度目标 联合反馈 多块流水线 完整性与性能对照'
a.output.parent.mkdir(exist_ok=True,parents=True);doc.save(a.output)
print(json.dumps({'report':str(a.output),'new_runs':new_runs,'new_successes':new_good,'figures':number},ensure_ascii=False))
