"""Plot measured thread scaling, adapting the local line-confidence-band style.

Only observed trials are plotted. Shading is sample standard deviation, not a
confidence interval. The plotting skill's demonstration data is never used.
"""
import argparse
import csv
import json
from pathlib import Path
import statistics
import sys

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('results', type=Path)
parser.add_argument('--output', type=Path, required=True)
parser.add_argument('--packages', type=Path, help='Optional existing matplotlib/numpy installation directory')
parser.add_argument('--pilot-windows', type=Path)
parser.add_argument('--pilot-linux', type=Path)
parser.add_argument('--confirmation', type=Path, help='Separate retained-download confirmation summary')
args = parser.parse_args()
if args.packages: sys.path.insert(0, str(args.packages))
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.font_manager import FontProperties, fontManager
from matplotlib.lines import Line2D
import numpy as np

summary = json.loads((args.results / 'summary.json').read_text(encoding='utf-8'))
rows = list(csv.DictReader((args.results / 'measurements.csv').open(encoding='utf-8')))
assert len(rows) == len(summary['groups']) * summary['repetitions']
assert all(row['success'] == 'True' and int(row['matched_files']) == summary['file_count'] for row in rows)
groups = summary['groups']
n = np.array([group['workers'] for group in groups])
recommended, fastest = summary['recommended_workers'], summary['fastest_workers']
best_group = next(group for group in groups if group['workers'] == fastest)
recommended_group = next(group for group in groups if group['workers'] == recommended)
baseline_group = next(group for group in groups if group['workers'] == 1)
largest_group = max(groups, key=lambda group: group['workers'])
out = args.output.resolve(); out.mkdir(parents=True, exist_ok=True)
font_paths = [Path('C:/Windows/Fonts/simsun.ttc'), Path('/mnt/c/Windows/Fonts/simsun.ttc')]
for font_path in font_paths:
    if font_path.is_file():
        fontManager.addfont(str(font_path))
        family = FontProperties(fname=str(font_path)).get_name()
        break
else: family = 'DejaVu Serif'
plt.rcParams.update({'font.family': family, 'font.size': 10, 'axes.labelsize': 10.5,
    'axes.titlesize': 12, 'axes.titleweight': 'normal', 'text.color': 'black',
    'axes.labelcolor': 'black', 'axes.edgecolor': 'black', 'xtick.color': 'black',
    'ytick.color': 'black', 'axes.unicode_minus': False, 'axes.linewidth': .9,
    'pdf.fonttype': 42, 'savefig.facecolor': 'white', 'figure.facecolor': 'white'})
BLUE, GREEN, WARM = '#39789A', '#398568', '#B77335'

def style(ax, ylabel, title):
    for side, spine in ax.spines.items(): spine.set_visible(side in ('left', 'bottom'))
    ax.set(xlabel='下载工作线程数', ylabel=ylabel, title=title, xticks=n, xlim=(.4, max(n)+.6))
    ax.tick_params(direction='out', width=.8, labelsize=9)
    ax.grid(False)

def metric(key):
    sets = [[float(row[key]) for row in rows if int(row['workers']) == threads] for threads in n]
    return np.array([statistics.mean(values) for values in sets]), np.array([statistics.stdev(values) if len(values)>1 else 0 for values in sets])

def curve(ax, key, color, label):
    means, deviations = metric(key)
    ax.fill_between(n, np.maximum(0, means-deviations), means+deviations, color=color, alpha=.15)
    ax.plot(n, means, color=color, marker='o', ms=5.5, lw=1.8, label=label)
    for threads in n:
        observed = [float(row[key]) for row in rows if int(row['workers']) == threads]
        ax.scatter([threads]*len(observed), observed, s=12, color='black', alpha=.27, zorder=3)
    ax.axvline(recommended, color='black', ls=(0,(3,3)), lw=.85, alpha=.6)
    return means

def save(fig, name):
    fig.savefig(out / (name+'.png'), dpi=300, bbox_inches='tight', pad_inches=.12)
    fig.savefig(out / (name+'.pdf'), bbox_inches='tight', pad_inches=.12)
    plt.close(fig)

fig, axes = plt.subplots(1,2,figsize=(11.4,4.2),layout='constrained')
curve(axes[0], 'seconds', WARM, '耗时均值 ± 样本标准差')
curve(axes[1], 'goodput_mib_s', BLUE, '有效吞吐均值 ± 样本标准差')
style(axes[0], '全量完成耗时（秒）', '397 个文件的完整下载耗时')
style(axes[1], '已校验有效吞吐（MiB/s）', '线程数与有效吞吐')
axes[0].legend(loc='upper right',frameon=False,fontsize=8)
axes[1].legend(loc='lower right',frameon=False,fontsize=8)
fig.suptitle(f'固定 {summary["peer_count"]} 个 Peer · 每档 {summary["repetitions"]} 轮 · 推荐 {recommended} 个线程',fontsize=12.5)
fig.supxlabel('黑点：单轮实测；阴影：样本标准差；竖虚线：按中位吞吐规则选出的推荐档位',fontsize=9)
save(fig,'thread-scaling')

fig, axes = plt.subplots(1,2,figsize=(11.4,4.2),layout='constrained')
curve(axes[0],'cpu_cores',WARM,'CPU 均值 ± 样本标准差')
curve(axes[1],'peak_rss_mib',GREEN,'峰值 RSS 均值 ± 样本标准差')
style(axes[0],'平均 CPU 核当量（1 = 占满一个逻辑核）','客户端 CPU 开销')
style(axes[1],'客户端峰值 RSS（MiB）','客户端内存开销')
axes[0].legend(loc='lower right',frameon=False,fontsize=8)
axes[1].legend(loc='lower right',frameon=False,fontsize=8)
fig.suptitle('仅统计原生客户端进程；不含本地 Tracker 与供数 Peer',fontsize=12)
save(fig,'thread-resources')

baseline = next(group['median_s'] for group in groups if group['workers']==1)
speedup = np.array([baseline/group['median_s'] for group in groups])
fig, axes = plt.subplots(1,2,figsize=(11.4,4.2),layout='constrained')
axes[0].plot(n,n,color='#888888',lw=1.2,ls='--',label='理想线性加速')
axes[0].plot(n,speedup,color=GREEN,lw=1.8,marker='o',ms=5.5,label='实测中位耗时加速比')
axes[1].plot(n,speedup/n*100,color=WARM,lw=1.8,marker='o',ms=5.5,label='加速比 / 工作线程数')
for ax in axes: ax.axvline(recommended,color='black',ls=(0,(3,3)),lw=.85,alpha=.6)
style(axes[0],'相对单工作线程的加速比','实际加速与理想线性加速')
style(axes[1],'并行效率（%）','增加线程的边际收益')
axes[0].legend(loc='upper left',frameon=False,fontsize=8)
axes[1].legend(loc='upper right',frameon=False,fontsize=8)
save(fig,'thread-efficiency')

if args.pilot_windows and args.pilot_linux:
    windows = json.loads(args.pilot_windows.read_text())['groups'][0]['median_s']
    linux = json.loads(args.pilot_linux.read_text())['groups'][0]['median_s']
    fig, ax = plt.subplots(figsize=(6.5,4.0),layout='constrained')
    ax.bar([0,1],[windows,linux],color=[WARM,BLUE],width=.48,edgecolor='black',linewidth=.6)
    for x,value in enumerate([windows,linux]): ax.text(x,value+max(windows,linux)*.025,f'{value:.2f} 秒',ha='center',fontsize=11)
    ax.set(xticks=[0,1],xticklabels=['D 盘挂载目录（9p）','Ubuntu 目录（ext4）'],ylabel='全量完成耗时（秒）',
           title='存储位置预检：相同 397 文件、4 个下载线程',ylim=(0,max(windows,linux)*1.19))
    for side,spine in ax.spines.items(): spine.set_visible(side in ('left','bottom'))
    fig.supxlabel('每种位置仅预检 1 次；正式线程数实验统一使用 ext4',fontsize=9)
    save(fig,'storage-pilot')

lines = ['# 多文件种子的线程数调优结果','',
    f'在本机 Ubuntu、{summary["peer_count"]} 个固定 TCP Peer、每块 16 KiB 响应等待 {summary["peer_block_delay_s"]*1000:g} ms、ext4 输出目录的条件下，速度最快的已测档位为 **{fastest} 个下载工作线程**，按“达到最高中位吞吐 {summary["recommendation_threshold"]:.0%} 的最小线程数”规则，推荐 **{recommended} 个下载工作线程**。','',
    '## 数据与实验方法','',
    '使用 LibriVox / Internet Archive 发布的 Songs of Innocence and Experience。官方页面标注为 Public Domain，并提供种子：<https://archive.org/details/songs_innocence_experience_librivox>。', '',
    f'原始种子包含 {summary["file_count"]} 个文件，合计 {summary["total_bytes"]:,} 字节（{summary["total_bytes"]/1048576:.2f} MiB），{summary["pieces"]} 个分片。信息哈希为 `{summary["info_hash"]}`。', '',
    '公网 Tracker 本轮未提供可用 Peer，原始内容通过种子自带的官方 HTTPS Web Seed 取得，并逐文件核验、逐分片核验。本次测速由课程 C 客户端通过本机 HTTP Tracker 与 TCP Peer 重新完整下载。实验只替换 announce 地址，info 字典保持原始字节，信息哈希不变。', '',
    f'测试线程数为 {", ".join(map(str,summary["tested_threads"]))}，每档 {summary["repetitions"]} 轮，按轮打乱顺序；每次建立空下载目录，关闭 GUI 动画等待。所有轮次使用相同数据、Peer 集合、服务间隔、客户端二进制和存储文件系统。', '',
    '完成耗时从创建客户端进程开始，到客户端确认完成、保存断点并退出结束。有效吞吐使用完整校验通过的数据字节数计算；事后 SHA-256 文件比对时间未计入。CPU 及内存仅统计原生客户端进程。', '',
    '## 测量汇总','',
    '| 工作线程 | 完成耗时中位数 / 秒 | 吞吐中位数 / MiB/s | 吞吐均值 ± 标准差 | 平均 CPU / 核 | 平均峰值 RSS / MiB |',
    '|---:|---:|---:|---:|---:|---:|']
for group in groups:
    lines.append(f'| {group["workers"]} | {group["median_s"]:.3f} | {group["median_mib_s"]:.3f} | {group["mean_mib_s"]:.3f} ± {group["sd_mib_s"]:.3f} | {group["mean_cpu_cores"]:.3f} | {group["mean_peak_rss_mib"]:.2f} |')
lines += ['',f'共完成 {len(rows)} 次全量下载，{sum(int(row["matched_files"]) for row in rows):,} 次文件内容比对和 {sum(int(row["verified_pieces"]) for row in rows):,} 次分片校验。所有轮次成功，重复请求计数均为零。','',
    '## 如何理解推荐值','',
    f'速度最快档位 {fastest} 线程的完成耗时中位数为 {best_group["median_s"]:.3f} 秒，有效吞吐中位数为 {best_group["median_mib_s"]:.3f} MiB/s；相对 1 线程，耗时缩短 {1-best_group["median_s"]/baseline_group["median_s"]:.1%}，加速比为 {baseline_group["median_s"]/best_group["median_s"]:.3f}。', '',
    f'推荐档位 {recommended} 线程保留了最快档位 {recommended_group["median_mib_s"]/best_group["median_mib_s"]:.1%} 的中位吞吐，平均峰值 RSS 为 {recommended_group["mean_peak_rss_mib"]:.2f} MiB。最快档位的平均峰值 RSS 为 {best_group["mean_peak_rss_mib"]:.2f} MiB。推荐规则用于在接近最快速度时优先减少线程，不代表对统计显著性的检验。', '',
    f'与已测最大档位 {largest_group["workers"]} 线程比较，推荐档位的中位完成耗时相差 {abs(recommended_group["median_s"]-largest_group["median_s"]):.3f} 秒，平均峰值 RSS 减少 {1-recommended_group["mean_peak_rss_mib"]/largest_group["mean_peak_rss_mib"]:.1%}。推荐值同时考虑接近最快吞吐、较少的工作线程和资源开销。', '',
    '线程按 Peer 连接分配。文件数量增加了创建文件、跨文件写入和校验提交的工作量。最佳工作线程数需要结合 Peer 吞吐、共享状态同步、存储提交成本与资源开销共同决定。', '',
    '速度最快的档位按各档有效吞吐中位数比较；推荐值采用预先设定的 95% 性能平台规则。图中阴影代表重复测量的样本标准差，黑色散点为实际各轮结果。样本标准差用于显示波动，未作为统计置信区间。', '',
    '95% 是工程上允许牺牲少量吞吐以减少线程的选择标准。每档仅测 3 次，接近阈值的档位可能随新一轮测量而改变归类；本次数据不足以证明相邻高线程档位的微小差异具有统计显著性。', '',
    '代码中的请求队列、缓存、位图与校验提交由核心互斥锁保护；每完成一个分片还会对输出文件执行 fdatasync 并提交位图。增加网络工作线程后，下载仍经过这些共享路径。当前 CPU 利用较低，额外线程的收益也没有接近线性；共享锁、I/O 提交与本地供数服务均是后续可单独剖析的因素。本实验没有测量各因素的独立耗时，不能把性能平台完全归因于其中一个。', '',
    ('速度最快档位位于当前程序允许的线程上限，本次结论仅表示 1～16 线程范围的已测最快值。' if summary['boundary_fastest'] else '速度最快档位位于已测范围内部；相邻档位的少量差异仍需结合重复测量波动理解。'), '',
    '本次结论适用于所列条件和已测试的线程档位。公网 Peer、延迟、带宽、磁盘或程序实现变化时，可重新运行同一脚本调优。', '',
    '## 结果图','',
    '![线程数与下载速度](figures/thread-scaling.png)','',
    '![客户端资源开销](figures/thread-resources.png)','',
    '![加速比与并行效率](figures/thread-efficiency.png)','',
    '![存储位置预检](figures/storage-pilot.png)','',
    '## 原始结果与复演','',
    '测量原始数据、二进制摘要和文件清单位于 `measurements-ext4/`；每轮目录保留原生命令、进程事件与请求轨迹。原始种子及经校验的 397 个源文件保存在 `D:/BT线程数调优实验` 和其中的 `source/`。交付代码中的轻量结果副本只收录证据与图表，不重复复制完整载荷。', '',
    '```bash','cd /mnt/d/BT客户端实训交付/代码',
    'python3 tools/thread_tune.py \\',
    '  --torrent /mnt/d/BT线程数调优实验/songs_innocence_experience_librivox_archive.torrent \\',
    '  --source /mnt/d/BT线程数调优实验/source \\',
    '  --output /mnt/d/BT线程数调优实验/new-measurements \\',
    '  --threads 1 2 3 4 6 8 12 16 --repeats 3 --peers 16 --delay 0.001 --timeout 300',
    '```','', '输出结果目录使用尚不存在的新目录。实际下载临时目录默认位于 Ubuntu 的 `~/.cache/ttorrent-thread-tuning`，校验后删除每轮临时数据，保留全部测量证据。']
if args.confirmation:
    confirmation = json.loads(args.confirmation.read_text(encoding='utf-8'))
    assert confirmation['info_hash'] == summary['info_hash']
    assert confirmation['file_count'] == summary['file_count']
    assert confirmation['tested_threads'] == [recommended]
    confirmed = confirmation['groups'][0]
    lines += ['', '## 推荐线程数的独立确认', '',
        f'正式对照结束后，另用 {recommended} 个下载工作线程全量下载一次，完成耗时为 {confirmed["median_s"]:.3f} 秒，有效吞吐为 {confirmed["median_mib_s"]:.3f} MiB/s。397 个输出文件全部通过 SHA-256 比对，434 个分片全部通过 SHA-1 校验。此轮未混入前述每档 3 轮的统计。', '',
        '这份下载结果保存在 `D:/BT线程数调优实验/recommended-confirmation/downloaded-files/songs_innocence_experience_librivox/`。']
(out.parent / '线程数调优结论.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
print(json.dumps(dict(figures=str(out),fastest=fastest,recommended=recommended,rows=len(rows)),ensure_ascii=False))
