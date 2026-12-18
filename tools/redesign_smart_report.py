"""A4 research report with planned pages, real code and audited observations."""
import argparse, json, math, re, statistics
from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED
from lxml import etree as E
from docx import Document
from docx.shared import Cm,Pt,RGBColor
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT,WD_CELL_VERTICAL_ALIGNMENT

p=argparse.ArgumentParser();p.add_argument('--source-root',type=Path,required=True)
p.add_argument('--figures',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
a=p.parse_args();root=a.source_root
s=json.loads((root/'研究结果.json').read_text(encoding='utf-8'))
base=root/'report-source-base.json'
if not base.is_file():base=root/'report-content.json'
old=json.loads(base.read_text(encoding='utf-8'))
old={title.split()[0]:[x for x in paragraphs if not x.startswith(('![','|','```'))] for title,paragraphs in old}
fm={f['id']:f for f in json.loads((a.figures/'figure-manifest.json').read_text(encoding='utf-8'))['figures']}
raw={name:json.loads((root/'formal-study'/name/'results.json').read_text()) for name in
 ['download','unchoke','public','threads','old-four','sync-ablation','explore-ablation']}
pub={r['variant']:r for r in s['public']}
names={'old-12':'旧版固定 12 线程','previous':'原选片策略对照','fixed':'新内核固定 4 线程',
       'intelligent':'在线智能调度','no-priority':'关闭文件优先级'}
def d(v,sc):return next(x for x in s['download'] if x['variant']==v and x['scenario']==sc)
def f(x,n=3):return '未完成' if x is None else f'{x:.{n}f}'
def O(key,*indices):return [old[key][i] for i in indices]
pages=[]
def page(title,*blocks):pages.append({'title':title,'blocks':list(blocks)})
def P(t):return {'type':'paragraph','text':t}
def H(t):return {'type':'subheading','text':t}
def F(k,caption=None):return {'type':'figure','id':k,'caption':caption or fm[k]['title'],'note':fm[k]['description']}
def T(title,headers,rows,widths=None):return {'type':'table','title':title,'headers':headers,'rows':rows,'widths':widths}
def C(title,text):return {'type':'code','title':title,'text':text.strip()}
def Q(text):return {'type':'equation','text':text}

page('智能下载策略与性能对比研究',
 P('计算机系统能力综合实训课程研究　　陈传哲　人工智能12402'),
 H('摘要'),
 P('本研究针对课程 BitTorrent 客户端中参数依赖人工设定、连接与工作线程绑定、多文件任务优先顺序不清晰等问题，构建具有观测、反馈和可解释调度规则的智能下载原型。研究同时讨论优化前与优化后的普通非阻塞 Peer 数量，独立管理工作线程数，并将文件目标映射到真实 SHA-1 校验块及 16 KiB 请求切片。为避免把所有收益归于单一算法，设置旧二进制对照、相同新内核中的策略对照以及单项消融。'),
 P('正式实验共 129 次，126 次完成，3 次未完成均为旧版在稀缺来源离场后缺少四个块。80 文件构造负载用于控制供数速度、离场时间和文件权重；397 文件公开种子用于多文件完整验收。所有成功轮次均比对落盘文件，下载实验不将动画等待计入测速，上传实验以接收端固定窗口内已核验的载荷为准。'),
 T('主要研究结果',['研究问题','本机已测结论','解释'],[
 ['普通非阻塞名额','优化前 6；优化后 6','两者另固定 1 个探索名额'],
 ['工作线程数量','最快档 16；资源推荐档 1','1 线程达到峰值中位吞吐的 98.74%'],
 ['397 文件完整耗时','旧版 36.712 s；在线版 4.364 s','同一内容经本机 TCP Peer 下载'],
 ['目标文件优先级','一致供数下约 0.51 s 可用','全量完成时间仍需单独评价']],[3.2,6.1,7.3]),
 H('研究贡献与阅读重点'),
 P('工程改动包括解耦连接与线程、普通授权的速率估计与反馈选参、跨文件优先级映射、稀缺块保护、切片窗口调整和新增覆盖文件的同步。参数学习使用 ε-greedy 与 EWMA；块选择使用有明确约束的分层贪心规则。它们分别解决不同层次的问题，不能以“使用了机器学习”概括全部实现。'),
 P('报告按概念边界、工程结构、算法原理、数量扫描、三级优先级、整体对照和完整性验收展开。图中保留原始轮次，主要汇总使用中位数；最小到最大值表示本次三轮的离散范围，不作为置信区间。推荐数量只适用于已测环境与候选档位。'))

pages[-1]['blocks'].append(T('改动与可验证的目标',['工程改动','直接目标','检查方式'],[
 ['线程与连接解耦','减少慢连接占用工作线程','原生线程与并行服务采样'],
 ['EWMA 与 ε-greedy','平衡利用和继续取得信息','数量扫描与三轮在线轨迹'],
 ['跨文件三级优先级','目标更早可用且边界正确','纯函数用例与目标完成时间'],
 ['新增覆盖文件同步','减少无关文件重复同步','相同内核的同步范围消融']],[5.0,5.8,5.8]))

page('一 研究目标与评价边界',
 *map(P,O('一',0,1)),
 T('三类容易混淆的控制量',['控制量','本机改变的行为','不能直接推出的结论'],[
 ['普通非阻塞名额 K','本机允许多少对端请求上传数据','不能直接命令远端给本机开放下载'],
 ['Peer 连接数量 P','保持多少套接字与数据来源','连接多不等于每条连接都能供数'],
 ['工作线程数量 T','多少原生线程轮转执行 I/O','线程数不必等于连接数'],
 ['文件或块优先级','本轮先请求哪些合法数据','目标更早完成不等于全量更快']],[3.2,6.5,6.9]),
 H('评价以完整性和资源约束为前提'),
 P('“最佳”首先应有可检验的目标。下载端把内容正确和任务可完成作为前提，分别比较全量完成耗时、目标文件相关块完成时间与资源开销；上传端比较接收端核验后的有效载荷速率。图表中的零、失败和缺测具有不同含义：失败轮次的运行时间不能作为成功下载耗时，尚未完成的目标也不能填写为零秒。'),
 Q('G = 已核验有效载荷字节数 / 观察时间 / 1048576　　单位 MiB/s'),
 Q('候选推荐值 = 达到最高已测中位吞吐 95% 的最小候选档位'),
 P('95% 是本研究为了减少边际资源浪费采用的工程容差，不是数学上的全局最优证明。最快档位与资源推荐档位均予保留，便于在吞吐、内存或 CPU 预算变化时重新选择。数量相同也可以是有意义的结果，不能为展示优化而人为制造不同的推荐值。'))

pages[-1]['blocks'] += [H('比较必须维持相同的观察位置'),P('例如，下载端的接收字节、通过哈希的字节和完成文件的字节并不总在同一时刻增加。缓存中可能已有很多数据，但缺少一个切片就无法完成所在块；一个文件又可能跨越多个块。若优化前取完整落盘时间、优化后取最后一次发送时间，计算出的加速比就失去意义。因此全量时间、目标文件时间、原生校验事件和供数端轨迹分别命名并独立解释。'),P('同样，普通授权的 6 个名额之外还保留一个固定探索名额，不能与其他实现口径不明的“总共 6 个”直接比较。线程数量则应在同一内核中扫描，跨架构比较时同步公布连接服务方式、存储路径和资源数据。本研究用工程整体对照回答最终效果，用同一内核对照解释具体机制。')]

page('二 工程结构与策略管理',
 P(O('二',0)[0]),F('01-system'),P(O('二',1)[0]),
 H('策略接口与执行机制分离'),
 P('策略对象返回数量与排序决策，执行层负责将决定转化为套接字操作和线程生命周期。这样能够在保持消息协议、缓存结构与磁盘校验路径一致的条件下，单独替换授权或选片规则。若把网络读取、选择最优节点和修改全局位图全部写进同一个函数，参数变化会同时改变多个环节，既难以定位错误，也难以解释性能来源。'),
 P('每个 Peer 的 busy 标志表示当前是否被工作线程短时领取，并不是“远端是否阻塞本机”的协议状态。领取前后在核心锁内检查和更新 busy，实际 poll、recv、send 在锁外执行。工作线程完成本轮服务后释放该连接，其他线程才能再次领取。这一约束避免两个线程同时读写同一个套接字状态。'))

page('二 工程结构与策略管理续',
 H('从 OOD 职责划分到当前 OOP 实现边界'),
 P('面向对象设计首先要求划清责任和状态归属，而不是只把一批 C 函数放进类中。当前 SmartPolicy 是使用不透明结构体实现的 C 策略对象，具备初始化、注册来源、观察、决策和销毁接口；线程执行器和协议模块继续复用课程代码。此前 C++ 会话封装保留用于对照，新内核仍为一进程一个会话，尚未将所有遗留全局变量迁入独立会话实例。'),
 T('模块职责与进一步封装方向',['职责对象','当前承担的任务','状态与边界'],[
 ['TorrentMetadata','解析文件列表、piece 长度和摘要','只读元数据；不决定授权'],
 ['TrackerClient','取得 HTTP compact IPv4 列表','维护发现结果；不处理块缓存'],
 ['PeerManager','连接状态、位图、busy 与离场','管理来源生命周期与可用性'],
 ['MessageCodec','生成消息、解析响应与残包','协议长度、字节序与合法性'],
 ['BufferManager','缓存切片、按块汇集数据','未通过校验的数据不得持久标记完成'],
 ['PieceMap','本机和远端的完成位图','有效位长度与尾字节边界'],
 ['SmartPolicy','授权名额、文件和块选择','拥有估计值、权重和块预留状态'],
 ['DownloadSession','组织启动、停止和资源回收','后续应集中持有全部会话状态']],[3.0,6.4,7.2]),
 P('表中对象名用于表达职责设计；实际工程对应 C 模块与已有 C++ 包装，并不意味着已经实现八个独立的 C++ 类。若进一步迁移，应让会话对象拥有元数据、连接集合、缓存和位图，通过明确接口把只读观察交给策略。析构或显式停止时，先通知工作线程退出并 join，再释放仍被线程引用的连接与缓存。'),
 P('可测性是封装是否有效的检查标准。跨文件优先级可作为不依赖网络的纯函数测试；协议消息可使用构造输入检查长度和边界；策略则可输入可用位图与观测速率，判断输出是否满足名额上限和块唯一所有权。这样既支持后续替换算法，也减少测试对真实公网状态的依赖。'))

pages[-1]['blocks'] += [C('当前 C 策略对象的接口职责示意', '''smart_init();                 /* 创建会话策略状态 */
smart_register(peer);        /* 注册已发现的来源 */
smart_tick(now, active);     /* 观察并返回线程目标 */
smart_disconnect(peer);      /* 释放来源占用的块 */
smart_free();                /* 线程结束后释放状态 */'''),P('初始化与清理的对称性能够降低资源泄漏和悬空引用风险。Peer 管理器移除连接前，必须先清理该来源的请求、缓存及块所有权，再让后续连接复用位置。对于未来真正支持多个会话的版本，还需要消除跨会话共享的全局指针，避免一个对象的停止破坏另一对象的位图或下载计数。')]

page('三 探索与利用的算法思考',
 P('在这一问题中，利用已有信息意味着优先选择当前估计收益较好的动作，例如向近期贡献较高的 Peer 授权，或选择已知能维持吞吐的线程数量。探索则为尚未充分观测或已经过时的动作提供试验机会。网络条件会变化，早期较慢的节点后来可能变快；完全贪心容易让早期测量误差长期主导选择。'),F('02-learning'),
 H('样本如何进入估计'),
 Q('Q(t+1,a) = 0.65 Q(t,a) + 0.35 r(t,a)'),
 P('EWMA 保留历史信息，同时提高新样本的作用。首次观测直接赋值，避免把尚未观察的动作误当成性能为零。后续若环境改变，连续的新样本会逐渐覆盖旧估计。系数 0.35 是当前工程参数，研究没有通过完整参数扫描证明它普遍最好，因此不能将其写成固定的理论最优值。'),
 P('ε-greedy 在初始化完成后，以 0.1 的概率随机选择候选档位，其余时间选择接近最高估计收益的最小档位。固定的乐观探索名额针对 Peer 身份补样本，ε-greedy 针对数量动作继续试探，两者作用于不同决策对象。把二者混在一起会使“优化普通名额”和“增加探索名额”失去可比性。'),
 P('探索也有成本。短任务可能在校准结束前就完成，带宽切换时的短窗口也可能产生噪声。因此本研究同时保留在线版与预先固定参数的新内核对照，检查自适应是否真正产生额外收益。对于稳定、短小的任务，复用已校准参数可能比重新试遍全部档位更合适。'))

page('四 普通非阻塞名额的实现',
 *map(P,O('三',0,1)),
 H('授权排序与数量选择是两个步骤'),
 P('数量学习器比较 1、2、4、6、8 个普通名额。普通排序在下载阶段依据对端的供数速率，在做种阶段依据本机已发出的有效载荷速率；基线使用单窗口速率，优化策略使用 EWMA。确定数量以后，才从已连接且感兴趣的候选中按评分选取普通授权对象。固定探索名额再从未被普通选择的来源中补足。'),
 C('数量学习器核心实现节选', '''double maximum=0;
for(int i=0;i<a->count;i++)
    if(a->value[i]>maximum)maximum=a->value[i];
for(int i=0;i<a->count;i++)
    if(a->value[i]>=maximum*.95){next=i;break;}
if(enabled && random_next(p)%10==0)
    next=(int)(random_next(p)%(unsigned)a->count);'''),
 P('候选数组按资源成本组织，满足 95% 阈值时优先使用较小普通名额。实际授权先撤销不再入选的节点，再发送新增授权；如果撤销消息暂时无法入队，旧许可仍计入预算。这是数量约束的一部分，不能只在排序数组中保留 K 个元素，却忽略线上仍然有效的授权。'),
 T('默认运行与实验中的控制参数',['参数','正常运行默认值','正式实验设定'],[
 ['普通名额观测周期','10 s','0.75 s'],['线程观测周期','1.0 s','0.6 s'],
 ['普通名额候选','1、2、4、6、8','保持相同候选'],['固定探索名额','1','1'],
 ['后续随机探索概率','0.1','0.1']],[5.0,5.8,5.8]),
 P('独立上传实验提供真正感兴趣的接收端，使数量控制器获得上传反馈；纯种子向本机供数而不请求本机数据时，不用下载速率训练上传名额。控制周期在实验中加快，目的是在短观察窗内看到决策过程，不能据此宣称已经验证长期互惠和公平性。'))

before,after=s['ordinary']
page('四 普通名额扫描与性能平台',
 P('授权扫描统一使用 12 个异速 TCP 接收端、4 MiB/s 总发送预算与 7.5 秒观察窗。每个候选数量独立重复三轮，普通名额之外均保留一个探索名额。两种排名模型共用新 I/O 内核，因而这里比较的是排名和授权模型，不把它表述为旧二进制全部行为的逐字复现。'),F('03-ordinary'),
 T('不同普通名额的有效上传吞吐',['普通名额 K','优化前中位 MiB/s','优化后中位 MiB/s','优化后相对 K=6'],[[g['regular'],f(g['upload']['median']),f(after['groups'][i]['upload']['median']),f(after['groups'][i]['upload']['median']/after['groups'][3]['upload']['median']*100,1)+'%'] for i,g in enumerate(before['groups'])],[3.1,4.5,4.5,4.5]),
 P('两种模型都在 K=6 附近进入共享带宽平台。K=8 并未继续提高有效吞吐，但更多同时活跃的发送路径增加了 CPU 时间。优化后的 K=4 约保留 K=6 的 90% 吞吐；若资源预算偏紧，它仍是值得考虑的折中，而不是把唯一推荐值写成不随目标变化的常量。'),
 P('K=6 优化后中位吞吐约为 3.892 MiB/s，与优化前的 3.888 MiB/s 很接近。三轮重复不足以认定这一微小差异具有统计显著性。更可信的结论是平台位置与容量约束相符，以及额外名额的边际收益已经很低。CPU 采用多线程累计时间，因此可能大于 7.5 秒墙钟窗口。'))

page('四 在线名额的选择过程',
 P('固定 K 的扫描回答“当前条件下哪些候选表现较好”，在线运行回答“开始时不知道答案，如何逐步取得观测”。两种实验应分别呈现。在线控制没有预读离线扫描的推荐值，先校准候选动作，再依据收益估计利用或探索。三次运行全部保留，避免把一条重叠曲线误认为只有一轮证据。'),F('04-auto-slots'),
 T('预先固定与在线选择的区别',['方案','普通名额或最终值','7.5 秒窗口中位 MiB/s'],[
 ['优化后预先固定','6',f(after['groups'][3]['upload']['median'])],
 ['在线自动选择','三轮末值均为 6',f(s['auto_upload']['upload']['median'])]],[5.1,5.4,6.1]),
 P('三轮最终都选择 6，与独立扫描的平台位置一致。但是在线全窗口中位吞吐只有约 3.167 MiB/s，低于预先固定 K=6 的运行。这段差距包含低数量档位校准和后续探索的代价，不能只展示最后收敛到 6 而省略启动阶段。'),
 P('图中起始数量与校准顺序来自实际轨迹，不把它重画为理想化的单调收敛曲线。网络调度的反馈还受到缓存、对端请求与发送短写影响；同一数量的观测值会随时间改变，估计值只能概括当前窗口的信息。'),
 P('进一步工程化时，可按网络与存储环境保存上次校准结果，启动先复用该值，当吞吐明显下降或任务足够长时再增加试探。该办法仍需独立验证，当前实现未将历史配置模型描述为已经完成的功能。'))

page('四 吞吐目标与上传分配',
 P('提高总吞吐并不必然使每一个 Peer 都受益。普通排序倾向选择当前贡献较高、能够较快接收数据的候选，慢接收端可能只得到探索机会。为检查这种结果，研究保留了全部接收端的有效字节量，而不是只保存总上传速度。'),F('05-allocation'),
 P('图中横线表示三轮最小到最大范围，实心符号表示中位数，黑色竖线表示接收端设定容量。每个接收端的有效速率同时受到总发送预算、授权时段和自身接收能力限制。它与容量设定不相等是正常现象，不能把未占满容量直接解释为实现错误。'),
 H('现阶段能够得出的结论'),
 P('两种排序模型的接收分配轮廓很接近，主要份额集中在中等编号的一组端点，一些容量更高的端点仍只获得少量数据。分配没有随容量单调增加，不能把总吞吐接近预算理解为每个来源都被充分利用。这个现象需要结合冷启动和授权时段继续核查，固定探索名额也不等于严格公平调度。'),
 P('如果课堂目标改为“优先确保每个用户都有最低带宽”，应把最低服务约束先落实到授权与发送预算，再在剩余资源上提高总吞吐。若目标是按长期贡献分配，则需要持续记录双方交换量及时间衰减。两类目标会改变最佳数量，不能直接沿用单纯吞吐优先的 K=6。'),
 P('当前上传路径在高 K 下 CPU 累积时间明显上升，提示令牌桶与套接字就绪扫描仍有优化空间。后续可先减少没有发送预算时的空转，并把接收分配与 CPU 时间共同纳入评价；本报告只给出实测现象，不把尚未实现的改动计算为性能收益。'))

fast=max(r['goodput']['median'] for r in s['threads'])
page('五 工作线程数量的反馈调优',
 *map(P,O('四',0,1)),F('06-threads'),
 T('同一新内核的线程扫描',['线程 T','完成耗时中位 s','峰值 RSS 均值 MiB','保留最快档吞吐'],[[r['workers'],f(r['seconds']['median']),f(r['rss']['mean'],2),f(r['goodput']['median']/fast*100,2)+'%'] for r in s['threads']],[2.4,4.8,4.9,4.5]),
 P('16 线程的中位耗时为 5.321 秒，1 线程为 5.389 秒，相差约 0.068 秒。1 线程仍保留最快档约 98.74% 的中位吞吐，因此满足 95% 平台规则。左图使用局部尺度观察小差异，并明确标注尺度；内存图从零开始，避免把线程成本夸张为数量级变化。'),
 P('“推荐 1 线程”仅适用于此新内核、这组异速来源和 ext4 输出条件。它与旧架构的一线程一来源含义不同，也不是停止使用多线程的结论。新内核仍能根据观察实际扩展至更多工作线程；若独立连接增多、锁粒度改变或磁盘更快，推荐值可能变化。'))

page('五 动态线程与进度反馈',
 P('动态调优必须观察真实工作线程是否创建、退出以及回收，不能用测试脚本中的异步任务数量代替原生线程数。图中选取交换快慢场景里完成耗时居中的一轮，将存活线程、接收速率和已校验进度放在共用时间轴上，分别标明单位。'),F('07-online'),
 C('缩减线程时的回收顺序节选', '''if(i>=target && running[i]) {
    atomic_store(&workers[i].retire,1);
    pthread_join(handles[i],NULL);
    running[i]=0;
    active--;
}'''),
 P('共享核心锁不应在 join 时一直持有，否则被回收线程可能需要同一把锁才能退出，从而形成等待。控制层先设置原子退出标志，工作线程结束本轮 I/O 后自行返回，控制层完成 join，再更新活动状态。放大线程数量也通过真实 pthread_create 执行。'),
 P('接收速率在短窗口内波动，而校验进度按完整 piece 跳变。临近结束时，有效可请求数据减少，低速尾部不必然意味着线程控制失效。反馈还可能落后于数据到达，因此短任务中的探索价值有限；当前曲线保留这种过程，没有用平滑或截去尾部制造稳定提升。'))

page('六 文件目标到校验块的映射',
 P(O('五',0)[0]),F('08-priority-map'),
 Q('文件区间 [s, e) 与块区间 [b, d) 重叠 ⇔ e > s 且 d > s 且 b < e'),
 C('跨文件优先级纯函数核心节选', '''int answer=1; long long start=0;
if(end<=begin)return answer;
for(int i=0;i<count;i++) {
    if(ends[i]>start && end>start && begin<ends[i]
       && priorities[i]>answer)
        answer=priorities[i];
    start=ends[i];
}'''),
 P('本次目标文件起点落在 piece 157 内，因此块 157 即使主要字节属于前一个文件，也必须继承目标文件的权重。块 158 和 159 为完整的 256 KiB 块，末块 160 仅剩 113 字节。请求端必须用真实长度构造尾请求，不能为了凑满 GUI 的 16 条显示分组而越过种子边界。'),
 P('半开区间能够避免两个相邻文件恰好接触时产生假重叠。零长度文件的开始与结束相等，不应抬高旁边块的权重；空查询区间同样直接返回默认权重。这类边界问题可以脱离网络单独测试，是把策略拆为纯函数的重要收益。'))

page('六 块选择与切片请求顺序',
 P(O('五',1)[0]),
 C('按权重 稀缺度与完成成本比较候选块', '''if(best<0 || priority>best_priority ||
   (priority==best_priority &&
    (copies<rarest ||
     (copies==rarest && cost<best_cost)))) {
    best=i; best_priority=priority;
    rarest=copies; best_cost=cost;
}'''),F('10-request-order'),
 P('这是一种有先后层级的贪心规则，不把几个评分简单加成无法解释的总分。先保证用户目标，其次保护当前稀缺数据，再减少完成文件所需的剩余块成本。若目标同时要求强可得性保障，可把稀缺保护提升为硬约束；当前实现采用的顺序应作为实验条件明确保留。'),
 P('图中的每个点都是供数端实际发出的切片或尾切片。目标文件相关块在新策略中较早被请求，显示了请求顺序发生变化。供数端的发送时间与客户端完成校验的时间不是同一件事，因此目标文件可用时间另取校验写入事件，避免把“已发出”误当成“已可靠完成”。'))

page('六 目标文件优先级的实测收益',
 P('文件权重是否起效，应直接看目标文件何时变为可用。实验把种子文件列表最后一个文件设为权重 7，其余为 1；对照保持载荷、来源和校验条件相同。关闭优先级的在线版仍保留线程反馈和存储路径，用于检查目标提前完成是否确实与三级优先级有关。'),F('09-priority-target'),
 T('目标文件相关块完成时间中位数',['实现','一致供数 s','异速供数 s'],[[names[v],f(d(v,'uniform')['target']['median']),f(d(v,'heterogeneous')['target']['median'])] for v in names],[7.4,4.6,4.6]),
 P('在一致供数场景中，旧版先后扫描到末尾文件，目标时间约为 6.39 秒；在线版约为 0.51 秒。关闭优先级后，即使线程自动选择仍然存在，目标时间又回到约 6 秒。这说明文件顺序具有独立的用户可见收益，不需要把所有差异都解释为线程数量造成。'),
 P('异速场景中，目标文件时间还会受来源选择和块所有权影响，不能保证每一轮都同样快。图中保留三次原始点与范围，不将一个最快点代替全部轮次。由于所有文件仍会完整下载，高权重表示优先请求，而不表示取消其他文件。'))

pages[-1]['blocks'].append(P('权重是外部目标而不是网络质量估计。用户提高某个文件的重要性，不应顺便提高其来源的速率分数；否则一个只持有重要文件的慢 Peer 会被错误解释为更快。当前实现分别维护文件权重与来源速率，并在合法块集合内执行分层选择，使每个规则的输入与业务含义一致。'))

page('六 切片窗口与完整文件可用性',
 P('切片层的决策目标是让已选择的块持续取得数据并尽快完成校验。当前实现优先补齐已经开始的块，按较低偏移发出连续请求；在途窗口依据观测速率与响应时间调整，并限制在 4 至 16 个切片之间。它影响的是等待与缓存，不改变种子的哈希边界。'),
 Q('窗口 W = 限制到 [4,16] 的 {4 + 向上取整(速率 × 响应时间 / 16384)}'),
 F('11-file-completion'),
 P('图中按真实文件区间与 SMART_COMMIT 事件重建完整文件数。每种方法都选择全量耗时居中的单轮，不能把它理解为三轮平均曲线。一个文件涉及的全部 piece 通过校验并完成写入后，才计为可用；跨文件块可能同时使多个文件完成，所以阶梯可能一次增加不止一个文件。'),
 P('目标提前完成与大多数文件的可用数量是两个互补指标。高优先级策略可能先保证一个指定文件，而其他 Peer 同时下载非目标块；整体文件完成曲线则显示剩余内容何时逐步可用。这比单一总进度条更能解释多文件下载中“已经收到很多字节却还没有完整文件”的现象。'),
 P('课堂 GUI 可以继续以红、蓝、绿呈现未接收、已接收和整块校验后的状态，但显示分组不能代替协议状态。构造种子的常规 piece 有 16 个切片，公开种子常规 piece 有 32 个；相同的 16 条界面分组应理解为显示单位。当前基础 GUI 与智能命令行引擎为独立入口，报告不把本图伪装为已接入智能引擎的界面截图。'))

pages[-1]['blocks'].append(P('在途窗口过小会使请求与返回之间出现等待，窗口过大则让更多字节停留在尚未校验的缓存中。当前实现对窗口设置上下界，但尚未通过逐一固定窗口的专门消融量化其独立收益。因此报告把它作为已实现的请求机制解释，不把它单独计算成一个已经证实的加速百分比。'))

page('七 对照实验设计与统计口径',
 P('所有正式性能轮次顺序执行，避免同时运行的基准互相抢占 CPU、磁盘或回环带宽。80 文件构造载荷由固定随机种子生成，总长度为 40 MiB 加 113 字节、共 161 个 piece；397 文件公开种子保持 info 字典和全部 piece 摘要不变，只在本机复演时替换 announce。'),F('19-topology'),
 T('129 次正式实验的构成',['实验阶段','组别与重复','正式轮次'],[
 ['下载主对照','5 种实现 × 4 种供数场景 × 3','60'],
 ['旧版 4 线程补充','一致供数 × 3','3'],['同步范围消融','异速供数 × 3','3'],
 ['关闭后续探索','交换快慢 × 3','3'],['线程数量扫描','6 个候选 × 3','18'],
 ['普通授权数量','2 种模型 × 5 档 × 3，加自动 3 次','33'],
 ['公开多文件验收','3 种实现 × 3','9'],['合计','126 成功，3 未完成','129']],[4.6,9.0,3.0]),
 P('一致供数为每个 16 KiB 响应等待 25 ms；异速场景前六个来源等待 80 ms，后六个等待 12 ms；交换快慢场景在启动约 2 秒后交换两组服务间隔。离场场景中四个稀缺块仅由一个来源提供，该来源 4 秒后停止服务。公开种子使用固定 16 个来源，每个响应等待 1 ms。'),
 P('下载结果保存在 WSL Ubuntu 的 ext4 目录，每轮新建输出，关闭 GUI 动画等待。CPU 与峰值 RSS 仅统计原生客户端进程；Python Tracker 与供数端不计入客户端资源。上传按客户端创建后 7.5 秒内的接收事件重算，晚到缓冲字节保留原始记录但不混入窗口吞吐。'),
 P('当前每个条件只有三轮，因此主要用于工程比较与故障复现。中位数减少单个极端轮次的影响，原始点和最小到最大范围则展示实际离散程度。报告不增加显著性星号，也不将窗口内部的大量切片当成独立重复样本。'))

page('七 与已有优化的整体对照',
 *map(P,O('六',0,1)),F('12-main-scenarios'),
 P('在一致供数环境中，各新内核方案的全量时间接近，在线调节带来的额外收益不稳定；异速和交换快慢场景中，新内核与来源选择可以减少慢连接占用。先固定新内核再改变策略，能够避免把线程解耦、文件同步和优先级一起变化造成的差异误认为同一算法的效果。'),
 P('原选片策略对照使用相同新内核复现此前稀缺优先及 ε-greedy 思路，适合隔离策略影响。它不能替代旧二进制的完整工程对照。图中五种方法共用时间刻度，失败离场轮次另行展示，避免让一次提前失败看起来比正常完成更快。'))

page('七 稀缺来源离场与完成率',
 P('离场实验关注数据是否还能凑齐，而不仅是成功轮次的速度。固定来源中的 Peer 0 独有 piece 107 至 110；它在约 4 秒后停止供数，其余来源没有这四个块。若策略一直优先处理普通块，即使已经完成大部分内容，最后仍可能因为稀缺块丢失而无法结束。'),F('13-rare-exit'),
 T('离场场景中的完整性验收',['实现','成功轮次','每轮最终完整块数'],[[names[v],str(d(v,'rare-leave')['success'])+'/3','157/161' if v=='old-12' else '161/161'] for v in names],[7.4,3.6,5.6]),
 P('旧版固定 12 线程的三次运行都缺少四个块并以失败退出，并非计时超时。原选片策略对照和新内核方案均完成三轮，说明在当前设置下保护稀缺数据比晚些时候提高平均速率更重要。图中位图直接来自校验事件，不用发送端已有数据推测客户端最终状态。'),
 P('该结果验证的是指定可控离场场景。若最后一个持有者在任何客户端取得数据前永久离开，调度算法无法恢复不存在的数据。后续应改变离场时刻、稀缺块位置和持有者数量，统计完成率分布，而不是将当前 3/3 扩展为任意网络条件的保证。'))

page('八 消融实验与性能来源',
 P('性能归因采用“保留共享路径，只关闭一个机制”的方法。同步范围对照保留同一新内核与固定四线程，仅恢复每个块同步全部文件；探索对照保留初始化校准，关闭其后的随机试探和低排名来源探测；优先级对照保留在线线程和存储路径，仅让文件等重要并关闭完成成本规则。'),F('14-ablation'),
 T('消融所回答的问题',['改动','比较的业务指标','解释范围'],[
 ['新增覆盖文件同步','异速环境的全量时间','定位没有新数据的重复同步成本'],
 ['后续探索开关','交换快慢时的全量时间','定位继续取得新信息的作用'],
 ['文件优先级开关','一致供数的目标文件时间','定位目标更早可用的作用']],[4.4,5.7,6.5]),
 P('文件同步优化减少无新增数据文件的 fdatasync，依然先同步数据文件，再同步临时位图并重命名；它不通过省略必要数据同步制造加速。公开多文件任务中，旧路径每次提交都访问大量文件，因而这种工程成本值得与选择算法分开讨论。'),
 P('探索消融保留了初始化阶段的候选观测，因此比较的是后续探索，而不是与全知调度器对照。当前交换快慢场景支持继续观测的作用，但稳定短任务中探索也可能降低即时吞吐。关闭优先级后的目标延迟则说明，用户可用时间与全量时间应分开衡量。'),
 P('三个对照的基准场景、机制和业务指标不同，不能把百分比相加，也不能把组合版本相对旧版的总加速全部归于 ε-greedy。代码、系统调用成本和策略规则都属于最终性能的一部分。'))

page('九 公开多文件种子的负载特征',
 P('公开种子 Songs of Innocence and Experience 包含 397 个文件、227086166 字节和 434 个 SHA-1 校验块。最初公网 Tracker 未返回可用 Peer，因此先从对应官方 Web Seed 取得内容，再对照原始种子的全部块摘要核验。后续性能实验由真实 C 客户端经固定的本机 TCP Peer 重新下载，不能称为公网速度测试。'),F('17-dataset'),
 T('两类实验负载',['项目','可控构造负载','公开多文件种子'],[
 ['文件数','80','397'],['总长度','41943153 B','227086166 B'],
 ['piece 长度','262144 B','524288 B'],['校验块数量','161','434'],
 ['典型请求切片数','每块 16 个','每块 32 个'],['空文件','0','2']],[4.6,6.0,6.0]),
 P('文件个数不能代替字节量。公开种子同时包含较大的音频内容与许多小文件，两个空文件也需要在文件列表和内容验收中正确保留。图中使用对数轴展示文件长度，并单独标出零长度项；按大小排序的累计字节曲线只用于理解负载，不表示调度的实际下载顺序。'),
 P('这种分布说明多文件任务的瓶颈可能来自文件系统调用数量，而不是单纯网络吞吐。每个 piece 可能覆盖不同文件，提交时只同步真正新增数据覆盖的文件，有机会减少无关开销。是否产生收益仍应以相同输入的消融和全量校验为准。'))

page('九 397 文件的完整下载对照',
 P('三种实现使用同一公开种子内容、固定 16 个本机 TCP 来源和相同服务等待，每种独立重复三轮。每轮下载目录全新，完成之后比对全部输出文件和原种子的 piece 摘要。图中同时报告全量完成时间与列表末尾目标文件时间，避免把目标提前完成误写为整个任务完成。'),F('15-public'),
 T('397 文件的完成耗时中位数',['实现','全量完成 s','目标文件 s','成功轮次'],[[names[v],f(pub[v]['seconds']['median']),f(pub[v]['target']['median']),str(pub[v]['success'])+'/3'] for v in ['old-12','fixed','intelligent']],[6.2,3.5,3.5,3.4]),
 P('旧版固定 12 线程的中位时间为 36.712 秒，在线智能版为 4.364 秒，相对加速约 8.41 倍，耗时缩短约 88.1%。该结果包含新网络内核、提交路径和调度的组合变化，不能解释为探索算法独立带来八倍收益。'),
 P('同一新内核预先固定四线程为 4.262 秒，反而略快于在线版。这是有价值的对照：在当前短任务中，自动扫描与线程创建回收带来启动成本，在线控制不保证每次都超过已知较好参数。研究的价值在于能够观察和更新选择，同时公布这一代价。'),
 P('源数据、原种子 info 字典和三轮命令均有记录。不同磁盘、更多来源、更高 RTT 或真正互惠的公网 Peer 可能改变排序，因此迁移部署时应重新校准，而不是直接引用本机结果作带宽承诺。'))

page('九 资源开销与结果的实际含义',
 P('下载速度提高后还需要检查 CPU 和内存是否产生不可接受的交换。CPU 秒数累计原生进程所有线程的运行时间；峰值 RSS 是各轮采样到的内存峰值。两者不包含 Python 供数端，也不能与 GUI 动画播放时间直接比较。'),F('16-resources'),
 T('公开种子下载中的客户端资源',['实现','CPU 秒均值','峰值 RSS 均值 MiB'],[[names[v],f(pub[v]['cpu']['mean']),f(pub[v]['rss']['mean'],2)] for v in ['old-12','fixed','intelligent']],[7.0,4.8,4.8]),
 P('新内核减少了多文件完成路径的重复工作，CPU 时间低于旧版；但为了保存更多策略状态、缓存及线程控制信息，内存峰值有所增加。因而“用时更少”不应写成“所有资源指标都更好”，应把时间收益与内存开销一并呈现。'),
 P('CPU 与 RSS 的单位和基准不同，本报告采用分图共用方法顺序，没有使用双纵轴把曲线人为对齐，也没有将它们归一化成缺少权重说明的综合分数。若后续环境对内存有硬上限，应先满足限制，再在可行配置中选择吞吐平台档位。'),
 P('上传场景与下载场景的资源现象也不同。固定上传预算下，高普通名额的 CPU 成本仍明显上升；公开种子下载中的 CPU 改善不能掩盖这一瓶颈。下一步应优先检查没有发送额度时的空转和就绪扫描频率，并在同一载荷与同一观察窗下重新比较。'),
 P('从系统能力训练角度看，这一过程要求同时理解线程调度、共享状态、网络 I/O 与存储提交。仅看一个平均速度无法判断优化是否可接受，完整的决策应说明目标、测量位置、资源预算以及内容一致性。'))

page('十 正确性验收与故障恢复',
 P('下载完成必须由内容一致性证明。切片到达时只更新接收状态，只有完整 piece 通过 SHA-1 并完成跨文件写入后才生成完成事件；用于断点恢复的位图还要在数据同步后提交。进度条、发送日志和接收字节数都不能单独代替这一完整过程。'),F('18-integrity'),
 T('额外正确性检查与适用边界',['检查类型','已执行的检查','验收依据'],[
 ['纯函数边界','跨文件、空区间、空文件、尾部','优先级与请求长度符合预期'],
 ['协议故障','错误载荷、来源离场、重新请求','完整文件内容一致'],
 ['并发检查','固定与在线模式的 TSan 场景','已覆盖场景无数据竞争报告'],
 ['内存与未定义行为','ASan 与 UBSan 集成场景','已覆盖场景无相应错误'],
 ['暂停与恢复','提交断点后重新启动','已持久完成块不重复下载'],
 ['磁盘损坏修复','破坏已完成数据后重启','重新校验并修复到内容一致']],[3.5,6.6,6.5]),
 P('测量版本与发布版本的关系明确保留。正式实验结束后补入空文件权重与空查询区间的边界防御，已核验不会改变两组实验负载的优先级向量；修补后的恢复及公开种子验收另行记录，没有混入 129 次测速。消毒器通过也只说明已覆盖场景，不能替代所有可能的并发证明。'),
 P('当前来源断开时会释放块预留，部分块可能需要从另一来源重新取得。必要重传与正常重复请求分别统计，避免把恢复成本隐藏起来。后续可研究切片级迁移与更细粒度的持久记录，但需要同时保持块哈希、跨文件边界和所有权一致。'))

page('十一 复现方法与总结展望',
 H('在 WSL Ubuntu 中复演'),
 P('先确认工作目录和输入种子，再构建并运行。性能实验应使用全新的输出目录并关闭 GUI 动画限速；课程演示与测速使用相同协议正确性要求，但不混用播放节奏。优先级文件每行由 1 至 7 的权重、一个制表符和种子中的相对文件路径组成，所有文件仍会完整下载。'),
 C('构建与运行命令', '''cd /mnt/d/BT客户端实训交付/代码
make -C vendor/smart -j4
make -C vendor/smart test
./vendor/smart/ttorrent --threads auto --regular auto \\
  --priority-file /path/to/priorities.tsv /path/to/input.torrent

# 使用本机实验平台附近的固定配置进行复核
./vendor/smart/ttorrent --threads 1 --regular 6 \\
  --optimistic 1 /path/to/input.torrent'''),
 P('完整实验由 tools/run_smart_study.py 按阶段顺序组织，参数要求提供原种子和已核验源数据目录。原始命令、逐次结果、切片事件、版本摘要与图表生成脚本均随代码保留。复核时先检查成功状态、最终校验块数和完整文件数，再比较时间；对于失败轮次，应优先检查最后持有者是否已经离场。'),
 H('总结'),
 P('本研究把原先依赖经验设置的下载参数，改造成具有明确观察对象、反馈指标和约束条件的调度过程。普通授权在本机测得的优化前后推荐值均为 6，说明共享带宽平台与接收容量约束决定了数量收益的上限；连接与线程解耦后，一个工作线程已能接近峰值吞吐。文件权重、稀缺度与切片窗口使指定目标更早可用，并在本次稀缺来源离场条件下保持完整性。公开种子的组合加速主要来自多处系统与策略改动，单项消融帮助区分其作用。'),
 H('展望'),
 P('下一阶段应优先降低上传限速路径的空转成本，再在不同 RTT、真实互惠 Peer 和独立网络环境中复测。数量选择可以引入按环境保存的历史校准值，减少短任务重复探索；块恢复可研究已接收切片的安全迁移；授权则需要按目标补充最低服务或长期贡献约束。每项改动都应保留同一输入、独立对照和内容校验，持续记录首次错误、完整命令及适用条件，使结论能够复演并随着环境变化修正。'))

pages[-1]['blocks'].append(T('复核时保留的最小记录',['记录内容','用于回答的问题'],[
 ['输入摘要与版本','是否下载同一内容、运行同一二进制'],
 ['完整命令与独立输出目录','参数与已有数据是否影响结果'],
 ['校验结果和逐轮原始事件','任务是否真正完成，失败发生在哪里']],[6.5,10.1]))

# Typography and page system: A4, black Songti, no header and no decorative cover.
extra={
 4:'以位图管理为例，保存字节数组的对象还应明确有效位长度，而不能只暴露一段可任意修改的内存。消息模块需要查询某块是否存在，策略模块需要遍历候选块，文件写入模块只在校验成功后设置完成位。通过限定这些接口，可以减少模块之间对内部编码的依赖；这也是从结构体包装走向职责封装的关键一步。',
 5:'ε=0.1 是概率规则，不保证每十次恰好探索一次。初始化补齐样本与此后的随机探索也要分别计数。对单个候选只观察一次，可能把当时恰好空闲或拥塞的状态当成长久能力；而过于频繁地试探，又会挤占当前有效配置的运行时间。当前实验用完整轨迹展示这一矛盾，没有把最后一次选择等同于整个任务期间都使用了最佳配置。',
 7:f'按优化后实测中位数计算，95% 阈值约为 {after["groups"][3]["upload"]["median"]*.95:.3f} MiB/s；K=4 的 {after["groups"][2]["upload"]["median"]:.3f} MiB/s 低于该值，因此在 1、2、4、6、8 的候选集合中，满足当前平台规则的最小数量是 6。若容差改为 90%，选择就可能改变。这样给出阈值与候选，比仅写一句“实验发现六个最好”更便于复核。',
 8:'在线轨迹中的档位变化不代表同时建立或关闭相同数量的 TCP 连接。数量变化主要改变本机允许上传的普通名额，连接仍可保留，用于交换控制消息和取得下一次观测。把连接、许可和有效载荷分别记录，能够检查控制器是否真的执行了决策，以及没有授权时为何仍可能看到协议消息。',
 9:'本实验没有把上传总量相同解释为用户体验相同：两个方案即使总速率相近，也可能把带宽分给不同来源。当前固定种子和三轮短窗中的分配接近，只能描述这一负载。更严格的公平比较还需要长任务、稳定身份与离场记录，才能区分暂时探测、长期忽略与正常容量差异。',
 11:'采样中还要区分工作线程与进程全部线程。当 16 个工作线程存活时，进程中另有执行控制循环的主线程，合计可以观察到 17 个原生线程；这与“开了 17 个下载线程”含义不同。线程累计创建次数也可能大于同时存活数量，因为动态过程会经历扩展、回收和再次创建。',
 12:'位图边界同样要使用有效长度。构造负载有 161 个有效块，位图需要 21 个字节，最后一个字节只有最高一位有效，其余七位不能当作真实分片。文件优先级的字节边界、块索引边界和位图的有效位边界虽然层次不同，但都要求先明确长度，再执行取余、比较和索引操作。',
 19:f'以各自对照的中位数计算，只同步新增覆盖文件相对同步全部文件的全量时间缩短约 {1-d("fixed","heterogeneous")["seconds"]["median"]/s["ablations"]["sync-ablation"]["seconds"]["median"]:.1%}；保留后续探索相对关闭探索的交换快慢耗时缩短约 {1-d("intelligent","changing")["seconds"]["median"]/s["ablations"]["explore-ablation"]["seconds"]["median"]:.1%}。它们是本次条件下的描述性比值，不是可相加的独立收益，也不代表所有运行都会同比例改善。',
 20:'空文件不占用传输载荷，仍属于最终验收的文件列表。它不能拥有独立的虚构 piece，也不能让邻块因区间边界而错误继承高权重。两个空文件在多文件总数、文件创建及最终比对中都应保留，在长度分布图中单独标明，使“397 个文件”与实际元数据保持一致。',
 21:f'预先固定四线程与在线版的耗时中位数只差约 {pub["intelligent"]["seconds"]["median"]-pub["fixed"]["seconds"]["median"]:.3f} 秒。三轮重复不足以判断这点差异的统计显著性，但足以提醒工程设计保留一个成本较低的固定入口。智能选择应在环境变化时重新取得信息，也应允许在已经校准且条件稳定时减少无必要的试探。',
 22:'资源数据还应结合任务阶段解释：建立连接、创建线程、收到大量数据与完成文件提交可能产生不同的峰值。当前报告保留原生事件和测量脚本，便于以后按阶段进一步定位；仅凭任务结束时的一次内存快照，不能替代全过程采样得到的峰值。',
 23:'暂停续传检查覆盖正常停止、重新启动以及修改磁盘数据后的修复。重新启动仍要验证位图声称完成的内容，不能直接相信上次保存的标志。当前测试结果也不自动等同于全部强制掉电场景的持久性保证；更严格的恢复语义需要单独设计故障注入及提交顺序验证。'
}
for number,text in extra.items():pages[number-1]['blocks'].append(P(text))
doc=Document();sec=doc.sections[0];sec.page_width=Cm(21);sec.page_height=Cm(29.7)
sec.top_margin=Cm(1.9);sec.bottom_margin=Cm(1.8);sec.left_margin=sec.right_margin=Cm(2.2)
sec.footer_distance=Cm(.8)
for st in doc.styles:
    if hasattr(st,'font'):
        st.font.name='宋体';st.font.color.rgb=RGBColor(0,0,0)
        rp=st.element.get_or_add_rPr();rf=rp.find(qn('w:rFonts'))
        if rf is None:rf=OxmlElement('w:rFonts');rp.insert(0,rf)
        for k in ['ascii','hAnsi','eastAsia','cs']:rf.set(qn('w:'+k),'宋体')
normal=doc.styles['Normal'];normal.font.size=Pt(12)
normal.paragraph_format.line_spacing=Pt(18);normal.paragraph_format.space_after=Pt(6)
normal.paragraph_format.first_line_indent=Pt(24)
for name,size in [('Title',20),('Heading 1',16),('Heading 2',12)]:
    st=doc.styles[name];st.font.size=Pt(size);st.font.bold=True
    pf=st.paragraph_format;pf.first_line_indent=Pt(0);pf.left_indent=Pt(0)
    pf.line_spacing=1.15;pf.space_before=Pt(0 if name!='Heading 2' else 5)
    pf.space_after=Pt(8 if name!='Heading 2' else 4);pf.keep_with_next=True
footer=sec.footer.paragraphs[0];footer.alignment=WD_ALIGN_PARAGRAPH.CENTER
footer.paragraph_format.first_line_indent=Pt(0)
field=OxmlElement('w:fldSimple');field.set(qn('w:instr'),'PAGE');footer._p.append(field)
doc.core_properties.title='智能下载策略与性能对比研究';doc.core_properties.author='陈传哲'
doc.core_properties.subject='普通非阻塞名额 工作线程与三级下载优先级的实测研究'
fig_no=tab_no=0;md=[]

def para(text,style=None):
    q=doc.add_paragraph(text,style=style)
    if style is None:q.alignment=WD_ALIGN_PARAGRAPH.JUSTIFY
    return q

def table(block):
    global tab_no
    tab_no+=1;q=para(f'表 {tab_no}　{block["title"]}')
    q.alignment=WD_ALIGN_PARAGRAPH.CENTER;q.paragraph_format.first_line_indent=Pt(0)
    q.paragraph_format.keep_with_next=True
    for r in q.runs:r.font.size=Pt(10.5)
    headers=block['headers'];rows=block['rows'];tab=doc.add_table(rows=1,cols=len(headers));tab.alignment=WD_TABLE_ALIGNMENT.CENTER
    tab.autofit=False;widths=block['widths'] or [16.6/len(headers)]*len(headers)
    for col,width in zip(tab.columns,widths):col.width=Cm(width)
    for i,values in enumerate([headers]+rows):
        cells=tab.rows[0].cells if i==0 else tab.add_row().cells
        for j,text in enumerate(values):
            cell=cells[j];cell.width=Cm(widths[j]);cell.text=str(text);cell.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER
            pr=cell._tc.get_or_add_tcPr();border=OxmlElement('w:tcBorders')
            for side in ['top','bottom','left','right']:
                edge=OxmlElement('w:'+side);edge.set(qn('w:val'),'single' if side=='top' and i==0 or side=='bottom' and (i==0 or i==len(rows)) else 'nil')
                edge.set(qn('w:sz'),'6');edge.set(qn('w:color'),'000000');border.append(edge)
            pr.append(border);m=OxmlElement('w:tcMar')
            for side,value in [('top',65),('bottom',65),('left',55),('right',55)]:
                node=OxmlElement('w:'+side);node.set(qn('w:w'),str(value));node.set(qn('w:type'),'dxa');m.append(node)
            pr.append(m)
            for q in cell.paragraphs:
                pf=q.paragraph_format;pf.first_line_indent=Pt(0);pf.space_after=Pt(0);pf.line_spacing=Pt(12.5)
                q.alignment=WD_ALIGN_PARAGRAPH.LEFT if j==0 else WD_ALIGN_PARAGRAPH.CENTER
                for r in q.runs:r.font.size=Pt(10.5);r.font.bold=i==0
        trpr=tab.rows[i]._tr.get_or_add_trPr();trpr.append(OxmlElement('w:cantSplit'))
        if i==0:trpr.append(OxmlElement('w:tblHeader'))
    q=doc.add_paragraph();q.paragraph_format.space_after=Pt(2);q.paragraph_format.line_spacing=Pt(2)
    md.extend([f'\n表 {tab_no}　{block["title"]}\n','| '+' | '.join(headers)+' |','|'+'|'.join(['---']*len(headers))+'|']+['| '+' | '.join(map(str,row))+' |' for row in rows])

for i,pag in enumerate(pages):
    heading=para(pag['title'],'Title' if i==0 else 'Heading 1')
    if i:heading.paragraph_format.page_break_before=True
    md.append('# '+pag['title'])
    for b in pag['blocks']:
        kind=b['type']
        if kind=='paragraph':para(b['text']);md.append(b['text'])
        elif kind=='subheading':para(b['text'],'Heading 2');md.append('## '+b['text'])
        elif kind=='equation':
            q=para(b['text']);q.alignment=WD_ALIGN_PARAGRAPH.CENTER;q.paragraph_format.first_line_indent=Pt(0)
            for r in q.runs:r.font.size=Pt(11)
            md.append(b['text'])
        elif kind=='table':table(b)
        elif kind=='figure':
            fig_no+=1;q=doc.add_paragraph();q.paragraph_format.first_line_indent=Pt(0)
            q.paragraph_format.space_before=Pt(3);q.paragraph_format.space_after=Pt(2);q.paragraph_format.keep_with_next=True
            q.paragraph_format.line_spacing=1.0
            q.alignment=WD_ALIGN_PARAGRAPH.CENTER
            inline=q.add_run().add_picture(str(a.figures/(b['id']+'.png')),width=Cm(16.6))
            inline._inline.docPr.set('descr',b['caption']+'。'+b['note'])
            q=para(f'图 {fig_no}　{b["caption"]}');q.alignment=WD_ALIGN_PARAGRAPH.CENTER
            q.paragraph_format.first_line_indent=Pt(0);q.paragraph_format.keep_with_next=True;q.paragraph_format.line_spacing=Pt(13)
            for r in q.runs:r.font.size=Pt(10.5)
            q=para('注：'+b['note']);q.paragraph_format.first_line_indent=Pt(0);q.paragraph_format.line_spacing=Pt(12)
            q.alignment=WD_ALIGN_PARAGRAPH.LEFT
            q.paragraph_format.space_after=Pt(6)
            for r in q.runs:r.font.size=Pt(9.5)
            md.append(f'![图 {fig_no}　{b["caption"]}](figures-redesigned/{b["id"]}.png)\n\n注：'+b['note'])
        elif kind=='code':
            para(b['title'],'Heading 2');q=para(b['text']);q.paragraph_format.first_line_indent=Pt(0)
            q.alignment=WD_ALIGN_PARAGRAPH.LEFT
            q.paragraph_format.left_indent=Cm(.15);q.paragraph_format.line_spacing=Pt(11.5)
            q.paragraph_format.space_after=Pt(7)
            for r in q.runs:r.font.size=Pt(10)
            md.append(b['title']+'\n\n```c\n'+b['text']+'\n```')

a.output.parent.mkdir(parents=True,exist_ok=True);doc.save(a.output)
# Remove colored or alternate-family defaults, including unused template styles.
with ZipFile(a.output) as z:parts={n:z.read(n) for n in z.namelist()}
for n,content in list(parts.items()):
    if not(n.startswith('word/') and n.endswith('.xml')):continue
    tree=E.fromstring(content)
    for node in list(tree.iter()):
        if node.tag==qn('w:pBdr'):node.getparent().remove(node)
        elif node.tag==qn('w:color'):node.attrib.clear();node.set(qn('w:val'),'000000')
        elif node.tag==qn('w:rFonts'):
            node.attrib.clear()
            for key in ['ascii','hAnsi','eastAsia','cs']:node.set(qn('w:'+key),'宋体')
        if 'typeface' in node.attrib:node.set('typeface','宋体')
        if node.tag=='{http://schemas.openxmlformats.org/officeDocument/2006/math}mathFont':node.set('{http://schemas.openxmlformats.org/officeDocument/2006/math}val','宋体')
    parts[n]=E.tostring(tree,encoding='UTF-8',xml_declaration=True,standalone=True)
with ZipFile(a.output,'w',ZIP_DEFLATED) as z:
    for n,content in parts.items():z.writestr(n,content)
text='\n\n'.join(md);a.output.with_suffix('.md').write_text(text,encoding='utf-8')
a.output.with_name('report-layout-redesigned.json').write_text(json.dumps(pages,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'planned_pages':len(pages),'figures':fig_no,'tables':tab_no,'text_characters':len(text),'output':str(a.output)},ensure_ascii=False))
