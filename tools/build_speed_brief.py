"""Generate the speed-first evidence summary from preserved measurements."""
import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
s=json.loads((ROOT/'results/speed-summary.json').read_text('utf-8'))
g=json.loads((ROOT/'results/speed-grants-summary.json').read_text('utf-8'))
audit=json.loads((ROOT/'results/speed-validation.json').read_text('utf-8'))
def value(scene,method):
    z=s['main'][scene][method]['seconds'];return f"{z['median']:.3f}" if z else '未完成'
lines=['# 下载速度优先实验说明','',
'以全部目标内容校验正确并落盘为前提，优先缩短完整下载耗时。资源消耗作为次要指标，取消原先达到峰值95%或98%后优先减少线程的折中规则。', '',
f"新增正式实验 {audit['formal_trials']} 轮，完整完成 {audit['complete_runs']} 轮，18轮失败保留。此前414轮作为历史阶段保留，不把不同网络模型的绝对速度混算。另有接口验收小载荷实验，不计入201轮正式性能统计。",'',
'## 与此前工程的比较','',
'同一128文件、64 MiB加113字节、257块载荷；每个单元三次独立运行。以下是成功完整耗时中位数，单位秒。', '',
'| 条件 | 课程12线程 | 原在线均衡 | 原深度学习 | 新内核固定快档 | 速度优先自动 |',
'|---|---:|---:|---:|---:|---:|']
for scene,name in [('lan','低延迟'),('latency','80 ms延迟'),('few-highrtt','少来源与200 ms延迟'),('changing','中途交换快慢'),('reciprocal','实际互惠')]:
    lines.append('| '+name+' | '+' | '.join(value(scene,v) for v in ['course-12','balanced','deep-balanced','speed-max','speed-auto'])+' |')
lines+=['',
'少来源高延迟条件中，自动版相较原在线均衡版完整耗时下降48.53%，相较课程12线程下降75.29%。这是整体工程比较，包含流水线与互惠正确性修复，不能全部归因于在线学习。固定快档与自动版共用新内核，才更适合衡量探索的边际作用。', '',
'自动版并非始终最快：低延迟无明显优势；交换快慢时慢于原在线均衡版；互惠条件下慢于固定快档。原深度学习模型保持冻结，没有在本轮新的延迟和发送预算模型上重训，因此不把它的结果描述成新模型的泛化证明。', '',
'## 具体算法与执行改动','',
'1. 在线奖励使用实际新增SHA-1校验字节/真实窗口时间。0.8秒窗口、EWMA更新（旧值0.6、新值0.4），叠加UCB式探索项。它是工程启发式，计数未折扣，不是具有标准折扣UCB理论保证的实现。',
'2. 从高并发档启动，探索四个联合快档：P/T/B/S/K分别为12/8/32/256/8、16/12/48/512/12、24/16/48/512/16、12/4/32/256/12。发现来源不足时裁剪P；在线线程只覆盖4/8/12/16，离线扫描另含1/2，不能声称全局最优。',
'3. P是活动下载来源上限，K是本机普通上传授权预算。“优化后的普通非阻塞数量”是同一K调整后的值，不是第二种槽。O是额外乐观名额，本轮主要固定为1。K不能强迫远端解除阻塞。',
'4. 每端最多8个块作业，跨块补充切片请求；全局最多48活动块、512待完成切片、12 MiB活动接收块。缩小目标时排空原请求，不丢弃部分块。授权预算由下一次0.75秒阻塞调度生效，遥测保留目标切换的过渡状态。',
'5. 块选择结合稀缺性保护与短块优先；切片在连续补齐/交错流水之间选择。唯一持有必需块的来源可以获得来源目标之外的调度机会，但这不等于已预留其网络带宽。',
'6. 保留合法Choke等待，接收仍匹配已有请求的在途载荷；上传用定位读访问已校验内容，不挤掉未完成接收块；连接离场释放全部作业。原生线程数与连接数解耦，同一套接字每轮只由一个工作者处理。','',
'## 单因素实验给出的边界','',
'| 研究项 | 本机已测结果 |', '|---|---|']
for scene,name in [('lan','低延迟线程'),('few-highrtt','高延迟线程')]:
    best=min(s['threads'][scene],key=lambda z:z['seconds']['median'])
    lines.append(f"| {name} | 最低中位数对应{best['T']}线程，{best['seconds']['median']:.3f}秒；小差异需结合三轮范围 |")
lines += [
'| 切片预算 | 16片55.914秒、32片29.311秒、64片15.088秒；128片后约14.79秒，平台区细微差异不足以证明普遍优劣 |',
f"| 普通槽K | 独立32文件互惠载荷中，已测最低中位数为K={g['best_K']}，另保留O=1；不是永久默认常数 |",
'| 切片顺序 | 连续3.946秒、交错3.954秒；范围重叠，不足以确认优劣 |',
'| 稀缺来源离场 | 两秒离场压力测试9轮全部未完成；需要期限与带宽联合调度，选片排序本身无法保证收齐 |','',
'普通槽实验使用32文件、16 MiB加113字节新载荷，固定T8/P16/B32/S256/O1。其绝对耗时不能与主实验128文件数据混算。普通槽从0到16各三轮；K=0仍保留一个乐观名额，不能解释为完全禁止上传。','',
'## 运行与接口','',
'```bash','bash scripts/start_platform.sh',
'# 独立的新目录，防止把已有下载当作新一轮',
'python3 scripts/run_speed_study.py --output-base runtime/reproduction',
'python3 experiments/speed_grants.py --output runtime/grants-reproduction','```','',
'下载API使用`policy: "speed"`，或`"speed-fixed"`启动固定高并发对照。`GET /api/downloads/{id}`中的`speed_control`返回P/T/B/S目标与实际值、K初值与调整值、实际授权、策略和校验吞吐。`POST /api/experiments`传入`{"kind":"speed"}`执行6轮真实小载荷协议验收；正式性能研究使用上述脚本。','',
'本机为WSL Ubuntu、AMD Ryzen 9 7940HX、32逻辑处理器。所有性能结果来自真实HTTP Tracker与TCP Peer、软件控制的重叠传播等待和发送预算，不能当作公网测速。原始命令、源码与二进制摘要、状态轨迹、上传内容验证、文件SHA256均随工程保存。原始JSON沿用的workers/regular是旧工具展示标签，真实参数按command.json和原生遥测核对；汇总以speed-normalized-results.csv为准。','',
'后续优先处理变慢来源上的积压和稀缺来源的收齐期限，再研究低开销探索门控。深度学习扩展应加入队列、窗口、速率变化和预计完成时间特征，用独立载荷重新训练与验收。','',
'报告：[速度优先版](智能下载研究报告-速度优先版.docx)。十组图同时提供PNG、PDF、SVG，原始数据点、中位数和最小至最大范围均保留。']
(ROOT/'docs/速度优先实验说明.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
readme=ROOT/'README.md';old=readme.read_text('utf-8')
if not old.startswith('# 下载速度优先'):
    top='''# 下载速度优先与智能下载实验平台

最新阶段以完整下载速度为首要目标，增加EWMA加UCB式联合调参、多块流水线与真实控制状态面板。201轮新增正式实验中183轮完整完成，失败记录全部保留。少来源高延迟时，自动版从原在线版28.679秒降至14.760秒；互惠场景自动版仍慢于新内核固定快档，不能称为全局最优。

[最新报告](docs/智能下载研究报告-速度优先版.docx) · [方法与结论](docs/速度优先实验说明.md) · [新内核](vendor/speed) · [实测审计](results/speed-validation.json)

![完整下载对比](results/figures/speed/01-速度优先与前期版本对比.png)

![独立参数扫描](results/figures/speed/10-普通授权与切片顺序的单因素对照.png)

启动：`bash scripts/start_platform.sh`，打开`http://127.0.0.1:8870`。默认速度优先自动，另保留固定快档及各历史版本作为对照。种子接口、下载接口、实验接口均保留，`policy: "speed"`启动新原生客户端，`kind: "speed"`执行小载荷验收。

下文保留此前研究阶段及其复演说明。网络模型不同的阶段不合并绝对耗时。

'''
    readme.write_text(top+old.replace('# BT 智能下载与深度学习实验平台','## 前期智能下载与深度学习实验平台',1),encoding='utf-8')
print('SPEED_BRIEF_WRITTEN')
