# 完整多文件种子的工作线程数调优

工具分为三步：取得并审计完整数据、执行原生 C 客户端参数扫描、从实际测量生成结果图与结论。现有 GUI 的演示等待不会用于性能测速。

## 取得公开数据

本次选择 LibriVox / Internet Archive 的 *Songs of Innocence and Experience*。种子条目页面为 <https://archive.org/details/songs_innocence_experience_librivox>，原始种子包含 397 个文件、227,086,166 字节、434 个 512 KiB 分片，信息哈希为 `3ddeb53ded64644a8c904e923622fb4f5349e3dd`。

`acquire_public_dataset.py` 可以先尝试原生客户端的公网 Tracker 路径；未获得可用 Peer 时，从原始种子对应的官方 HTTPS Web Seed 取得所有文件。完成后逐文件核验、逐分片核验，并保存原始种子、获取方式、文件 SHA-256 与校验清单。

在 Windows PowerShell 中执行的示例：

```powershell
python tools/acquire_public_dataset.py --output D:/BT线程数调优实验 --client D:/BT客户端实训交付/代码/vendor/basic/ttorrent
```

数据已经存在且文件摘要一致时会复用。下载器不会绕过证书校验。报告中的公网发现与本地可控测速分开记录。

## 在 Ubuntu 中扫描线程数

```bash
cd /mnt/d/BT客户端实训交付/代码
python3 tools/thread_tune.py \
  --torrent /mnt/d/BT线程数调优实验/songs_innocence_experience_librivox_archive.torrent \
  --source /mnt/d/BT线程数调优实验/source \
  --output /mnt/d/BT线程数调优实验/new-measurements \
  --threads 1 2 3 4 6 8 12 16 --repeats 3 --peers 16 --delay 0.001 --timeout 300
```

每次运行使用尚不存在的新结果目录。默认下载工作目录为 Ubuntu 的 `~/.cache/ttorrent-thread-tuning`。该目录应位于固定的文件系统上；用 `df -T` 可以查看。`--work-root` 可指定其他实际下载目录。Windows 挂载目录和 Ubuntu ext4 目录应单独组织实验，不能将两种存储位置混在同一统计组。

脚本将公开种子的 info 字典逐字节复制到本地 Tracker 版本，保持相同信息哈希、文件顺序、字节总量和分片哈希。固定提供 16 个 Peer，所有档位都可发现同一 Peer 集合。每个 Peer 响应 16 KiB 请求前等待 1 ms；不设置 GUI 动画节流。

每轮打乱线程档位的执行顺序。每次从空下载目录开始，全量下载后检查原生完成事件、所有分片的校验计数、所有输出文件的 SHA-256、实际 pthread ID 数量、原生进程峰值线程数、重复请求计数及接收字节总量。校验后的临时下载目录会清理，结果目录保留每轮命令、请求轨迹和原生事件。

`--keep-download` 会在首轮保留所选最小线程档位的一份完整下载副本。可在确定推荐值后，单独指定该档位、执行一轮确认，并保留实际下载结果。

## 选择准则

速度最快的已测档位，按各档已校验有效吞吐的中位数比较。推荐值按预先设定的规则计算：在达到最快中位吞吐 95% 的档位中选择线程数最少的一档。`--near-best` 可配置该阈值。

输出还包括完成时间均值与标准差、客户端 CPU 秒数及平均 CPU 核当量、峰值 RSS、实际重叠网络服务数和成功率。原生进程峰值线程数应为下载工作线程数加一个主线程，避免把 Python HTTP 服务线程混入客户端并发指标。

推荐值对应本次数据、Peer 数量、服务间隔、存储文件系统和实现版本。原生客户端的有效线程上限为 16。结果保留客户端二进制 SHA-256，以便以后换版本时重新调优。

## 绘图

```bash
python tools/plot_thread_tuning.py /path/to/measurements \
  --output /path/to/experiment/figures \
  --pilot-windows /path/to/windows-pilot/summary.json \
  --pilot-linux /path/to/linux-pilot/summary.json
```

绘图需要 numpy 和 matplotlib；`--packages` 可指定已有安装目录。输出为 300 dpi PNG 与矢量 PDF。速度、耗时、CPU、内存和并行效率均来自原始轮次，阴影为样本标准差，不作为置信区间。最后两项预检参数用于生成存储位置对照图，分别标注每种位置只做过一次预检。
