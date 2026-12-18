"""A concise, measured answer accompanying the full course report."""
import json,shutil
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
S=json.loads((ROOT/'results'/'advisor-summary.json').read_text(encoding='utf-8'))
M=json.loads((ROOT/'models'/'training-summary.json').read_text(encoding='utf-8'))
def get(key,**values):return next(r for r in S[key] if all(r.get(k)==v for k,v in values.items()))
lines=['# 导师问题对应的结果与结论','',
'新增 285 轮真实协议实验全部完成，包括 162 轮槽位联合扫描、54 轮下载线程扫描、9 轮课程基础版复测和 60 轮训练后独立验收。每格三轮，使用中位数与最小至最大范围，不宣称微小差异显著。','',
'## 智能下载是否比课程作业更好','']
old=get('course',T=1);new=get('download_seconds',scenario='uniform',T=1)
lines.append(f'同一 80 文件同速来源下，课程基础单线程版完整耗时中位数为 **{old["median"]:.3f} 秒**，新内核单线程为 **{new["median"]:.3f} 秒**，约为前者 **{old["median"]/new["median"]:.2f} 倍吞吐**。前期 397 文件对照中，旧内核 12 线程为 36.712 秒，原在线版为 4.364 秒。整体工程有效，但大幅提速不能全部归因于在线学习。')
lines+=['','## 是否已经最好','',
'不能作出普遍最优结论。新内核固定参数版在某些任务中比在线版更快，下载中的模型方案也没有在所有条件下胜出。当前只比较有限档位、已知场景和本机受控传输。','',
'## 为什么是四加一','',
'本工程把普通槽 K 与额外乐观槽 O 分开配置，4+1 最多五个授权。它是一个对照设置，不是协议或数学保证的最优值。原始四名额计数包含感兴趣的乐观授权，故本次同时测试 3+1。','',
'| 接收条件 | 纯吞吐最快 T/K/O | 峰值 MiB/s | 98% 门槛下的资源推荐 T/K/O | 推荐 MiB/s |',
'|---|---|---:|---|---:|']
for scenario,label in [('upload','容量固定'),('changing','中途变化')]:
    r=S['slot_recommendations'][scenario];fast=r['fastest'];resource=r['resource_recommendation']
    lines.append(f'| {label} | {fast["T"]}/{fast["K"]}/{fast["O"]} | {fast["median"]:.3f} | {resource["T"]}/{resource["K"]}/{resource["O"]} | {resource["median"]:.3f} |')
lines+=['','“最佳”随目标变化。T 管执行资源，K/O 管上传授权，不能因变多线程就同比扩大槽位。O 还影响新 Peer 的服务机会，应该同时看吞吐和覆盖。','',
'## 深度学习扩展是否实际运行','',
'已训练 6→16→8→1 ReLU 网络，三个固定随机种子组成集成。模型预测候选吞吐，既可固定选参，也可作为 C 客户端 ε-greedy 的起始收益估计；真实反馈继续更新。完整第 3 轮保留测试，训练后又独立运行 60 轮，不使用训练损失代替下载效果。','',
'| 下载条件 | 固定 4+1 秒 | 原在线秒 | 模型固定秒 | 模型混合秒 |','|---|---:|---:|---:|---:|']
policies=['fixed-4+1','epsilon','deep-fixed','deep-hybrid']
for scenario,label in [('uniform','同速'),('heterogeneous','异速'),('changing','中途交换快慢')]:
    rr=[get('evaluation_seconds',role='download',scenario=scenario,policy=policy) for policy in policies]
    lines.append('| '+label+' | '+' | '.join(f'{r["median"]:.3f}' for r in rr)+' |')
lines+=['','| 上传条件 | 固定 4+1 MiB/s | 原在线 MiB/s | 模型固定 MiB/s | 模型混合 MiB/s |','|---|---:|---:|---:|---:|']
for scenario,label in [('upload','容量固定'),('changing','中途交换容量')]:
    rr=[get('evaluation',role='upload',scenario=scenario,policy=policy) for policy in policies]
    lines.append('| '+label+' | '+' | '.join(f'{r["median"]:.3f}' for r in rr)+' |')
lines+=['','下载差异较小且并非一致改善；本次上传配置的收益更明确。原生传输计时不含启动前推理，实际部署推理成本另见 `results/inference-performance.json`。模型只能覆盖已知场景和有限候选，未知场景回退到原在线调度。','',
'## 接口与复现','',
'- `POST /api/torrents`：上传并解析真实种子。',
'- `POST /api/demo`：启动本机真实 Tracker 与 TCP Peer，提供可运行的演示种子。',
'- `POST /api/downloads`：启动 course、smart 或 deep 客户端。',
'- `POST /api/experiments`：运行预定义实验，读取状态与实际结果。',
'- `GET /api/models/recommend`：返回模型建议和适用范围。',
'- `GET /api/openapi.json`：完整路径说明。','',
'通过 15 项接口、元数据与梯度测试，以及浏览器中的种子加载、原生下载、暂停继续、模型接入、结果筛选和移动端检查。演示下载的 16 个文件与 33 个分片均复核通过。','',
'![线程与槽位联合扫描](../results/figures/advisor/05-线程与槽位联合扫描.png)','',
'![独立下载验收](../results/figures/advisor/12-深度学习下载独立复测.png)','',
'![独立上传验收](../results/figures/advisor/13-深度学习上传独立复测.png)','',
'详细论证、三轮范围、资源消耗和界面截图见《智能下载研究报告-导师扩展版》。']
answer='\n'.join(lines)+'\n'
(ROOT/'docs'/'导师问题答复.md').write_text(answer,encoding='utf-8')
delivery=Path(r'D:\BT客户端实训交付\智能下载研究\导师答疑与扩展')
(delivery/'导师问题答复.md').write_text(answer.replace('../results/figures/advisor/','优先交付对比图/'),encoding='utf-8')
figures=delivery/'优先交付对比图'
for folder in [ROOT/'results'/'figures'/'prior',ROOT/'results'/'figures'/'advisor']:
    for file in folder.iterdir():
        if file.suffix in ['.png','.pdf','.svg','.csv']:
            shutil.copy2(file,figures/file.name)
shutil.copy2(ROOT/'results'/'figures'/'advisor'/'figure-manifest.json',figures/'新增图表来源.json')
shutil.copy2(ROOT/'results'/'advisor-summary.json',delivery/'新增实验统计.json')
readme=ROOT/'README.md';text=readme.read_text(encoding='utf-8')
marker='## 一 4+1 的定义和依据'
intro='''## 最新实测与报告

新增 285 轮原生实验全部完成。下载中的深度学习方案并非普遍更快；上传配置的收益更明确。完整结果、适用范围和资源代价见 [导师问题答复](docs/导师问题答复.md) 与 [课程报告](docs/智能下载研究报告-导师扩展版.docx)。

![联合扫描](results/figures/advisor/05-线程与槽位联合扫描.png)

![模型独立下载复测](results/figures/advisor/12-深度学习下载独立复测.png)

![模型独立上传复测](results/figures/advisor/13-深度学习上传独立复测.png)

'''
if '## 最新实测与报告' not in text:readme.write_text(text.replace(marker,intro+marker),encoding='utf-8')
print('Advisor answer and 13 measured figure groups staged for delivery.')
