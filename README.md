# 下载速度优先与智能下载实验平台

最新阶段以完整下载速度为首要目标，增加EWMA加UCB式联合调参、多块流水线与真实控制状态面板。201轮新增正式实验中183轮完整完成，失败记录全部保留。少来源高延迟时，自动版从原在线版28.679秒降至14.760秒；互惠场景自动版仍慢于新内核固定快档，不能称为全局最优。

[最新报告](docs/智能下载研究报告-速度优先版.docx) · [可视化界面与启动说明](docs/可视化界面使用说明.md) · [方法与结论](docs/速度优先实验说明.md) · [新内核](vendor/speed) · [实测审计](results/speed-validation.json)

![完整下载对比](results/figures/speed/01-速度优先与前期版本对比.png)

![独立参数扫描](results/figures/speed/10-普通授权与切片顺序的单因素对照.png)

启动：`bash scripts/start_platform.sh`，打开`http://127.0.0.1:8870`。默认速度优先自动，另保留固定快档及各历史版本作为对照。种子接口、下载接口、实验接口均保留，`policy: "speed"`启动新原生客户端，`kind: "speed"`执行小载荷验收。

下载页面提供4个文件、8个校验块的小型演示，以两行文件卡片展示完整过程；高级参数和运行日志默认收起。演示供数节奏单独放慢，便于观察红、蓝、绿切片变化；正式性能实验继续使用独立载荷和网络配置。

![四文件一屏下载可视化](docs/assets/compact-download.jpg)

[可视化前端源码](web/) · [下载服务与演示供数端](api/) · [老师要求对应的实时参数效果图](results/figures/teacher-controls/)

下文保留此前研究阶段及其复演说明。网络模型不同的阶段不合并绝对耗时。

## 前期智能下载与深度学习实验平台

本项目在课程 BitTorrent 客户端基础上，比较课程基础版、线程与连接解耦后的客户端、ε-greedy 在线调度和神经网络辅助调度。提供原生 C/C++ 源码、可复现实验、训练权重、种子接口及实验平台接口。

现有 397 文件受控实验中，课程旧版 12 线程的耗时中位数为 36.712 秒，新内核固定 4 线程为 4.262 秒，在线版为 4.364 秒。在线版明显优于旧内核，但并非每次都快于新内核固定版。完整比较和后续独立实验见 `docs/` 和 `results/`。这些是本机真实 TCP 实验，不能当作公网测速。

## 最新实测与报告

新增 285 轮原生实验全部完成。下载中的深度学习方案并非普遍更快；上传配置的收益更明确。完整结果、适用范围和资源代价见 [导师问题答复](docs/导师问题答复.md) 与 [课程报告](docs/智能下载研究报告-导师扩展版.docx)。

![联合扫描](results/figures/advisor/05-线程与槽位联合扫描.png)

![模型独立下载复测](results/figures/advisor/12-深度学习下载独立复测.png)

![模型独立上传复测](results/figures/advisor/13-深度学习上传独立复测.png)

## 一 4+1 的定义和依据

本工程使用 **K 个普通上传授权 + O 个额外乐观上传授权**。所以 4+1 的上限是 5 个对端。它是一个对照设置，不是最优性的结论。

BEP 3 的原始说明中，感兴趣的乐观授权计入四个允许下载的名额，不能直接据此得出“四个普通槽外加一个乐观槽”。本项目明确拆分 K、O，另行扫描验证。[协议原文](https://www.bittorrent.org/beps/bep_0003.html)

线程数 T 管理执行资源，K/O 管理上传授权。单线程可轮转服务多个连接，不能把“8 线程”直接等同于“8 个上传名额”。从只向本机供数的完整种子下载时，增加本机上传槽也不能命令对端加快下载。

## 二 启动实验平台

环境为 Windows 的 WSL Ubuntu 或原生 Ubuntu。需要 GCC、G++、Make、OpenSSL 开发库、Python 3.10+。

```bash
sudo apt-get update
sudo apt-get install -y build-essential libssl-dev python3 python3-venv
bash scripts/start_platform.sh
```

浏览器打开 <http://127.0.0.1:8870>。Windows 也可运行项目中的 `启动实验平台.ps1`。Web 服务、种子解析与模型推理只依赖 Python 标准库；训练和绘图才需要额外依赖。

下载页面支持上传种子、选择课程基础版/在线智能调度/深度学习配置、启动原生程序，以及暂停与继续。每个文件单独展示，红色表示待接收，蓝色表示已接收，绿色表示所在分片已经通过 SHA-1 校验。尾切片按实际字节比例缩短。当前原生客户端支持 HTTP Tracker 和 TCP Peer。

## 三 种子接口

```bash
curl -X POST http://127.0.0.1:8870/api/torrents \
  -H 'Content-Type: application/x-bittorrent' \
  --data-binary @fixtures/demo.torrent
```

返回种子编号 `id`、原始 `info_hash`、文件列表、每个文件的全局字节区间、分片大小与数量。种子解析保留原始 info 字典字节，拒绝路径越界、重复路径和不合法的编码。

```bash
curl -X POST http://127.0.0.1:8870/api/downloads \
  -H 'Content-Type: application/json' \
  -d '{"torrent_id":"替换为上传返回的id","policy":"deep","profile":"uniform"}'
```

`GET /api/downloads/{id}` 返回真实接收切片、校验分片、文件进度与线程状态。`POST /api/downloads/{id}/pause`、`resume`、`cancel` 控制该任务。种子上传只解析元数据，不会自动启动下载。

## 四 实验平台接口

```bash
curl -X POST http://127.0.0.1:8870/api/experiments \
  -H 'Content-Type: application/json' -d '{"kind":"smoke"}'
curl http://127.0.0.1:8870/api/studies
curl 'http://127.0.0.1:8870/api/models/recommend?role=download&profile=uniform'
```

实验类型包括 `smoke`、`download`、`joint`、`evaluate`。`GET /api/experiments/{id}` 返回状态、原始结果和日志。实验与下载任务串行运行，避免同机竞争污染性能测量。OpenAPI 文档位于 `/api/openapi.json`。

## 五 重现实验

```bash
make -C vendor/basic -j2
make -C vendor/strategy -j2
make -C vendor/smart -j2
make -C vendor/deep -j2
python3 scripts/run_teacher_study.py
```

新增实验计划在运行前写入 `plan.json`。联合扫描为 T∈{1,4,8}、K∈{3,4,6}、O∈{0,1,2}，固定与中途变化两类接收容量，各重复 3 次，共 162 轮；下载线程扫描 54 轮；课程基础单/多线程补测 9 轮。独立模型验收再运行 60 轮。

每轮使用实际 HTTP Tracker、TCP Peer、原生 ELF 程序。保存客户端命令、二进制摘要、接收端载荷记录、校验事件、CPU、RSS 和结果。上传吞吐按接收端固定时间窗内核验的字节计算。GUI 动画不参与计时。每档独立轮次范围是最小至最大值，不是置信区间。

`experiments/data/` 中的原始结果与模型权重一并交付。体积较大的构造载荷可以由固定随机种子重新生成，不需要提交到 GitHub。

## 六 深度学习扩展

使用 6→16→8→1 的 ReLU 多层感知机，分别拟合下载与上传配置的有效吞吐；三个固定随机种子的模型组成小型集成。训练代码显式实现前向传播、反向传播和 Adam，推理只用标准库。通过有限差分测试检查梯度。

输入包含候选 T/K/O 和明确给定的网络场景。场景来自实验设置；本版本没有宣称能从任意公网自动识别场景。第 1 轮训练，第 2 轮选择训练轮数，再用第 1、2 轮重拟合；第 3 轮保持为完整独立测试。最终还用全新的原生协议运行比较固定参数、ε-greedy、模型固定配置和模型加在线反馈。

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-learning.txt
python3 -m models.train
python3 experiments/evaluate_models.py --output experiments/data/model-evaluation
```

```bash
python3 scripts/deep_download.py path/to/input.torrent --profile uniform
```

神经网络先预测候选收益，生成 `neural-priors.tsv`。`vendor/deep` 校验输入并把预测作为 ε-greedy 的起始估计，后续真实载荷反馈通过 EWMA 更新。日志中的 `SMART_NEURAL_PRIOR` 证明客户端读取了模型先验；`SMART_STATE` 记录真实线程变化。模型预测不记为性能实测。未知场景或模型缺失时回退到原在线调度。

“最佳”只指当前条件与有限候选集合。神经网络不保证优于固定参数，也不提供全局最优证明。下载模型选择 T；上传模型联合选择 T/K/O，混合版做种时用上传收益更新普通槽。长期互惠、公网发现和跨机器泛化仍须独立验证。

当前回退按场景标签和模型文件是否存在判断，尚未自动检测全部载荷或拓扑偏移。界面中的 16 文件、4 Peer 演示用于验证接口和原生传输，不作为 80 文件训练域之外的性能泛化证据。

## 七 源码结构与验证

| 路径 | 内容 |
|---|---|
| `vendor/basic/` | 课程基础内核，保留单线程和原多线程对照 |
| `vendor/smart/` | 现有 ε-greedy 与 EWMA 客户端，不修改其对照算法 |
| `vendor/deep/` | 接收模型先验、继续在线反馈的原生客户端 |
| `models/` | 神经网络训练、纯 Python 推理、模型到客户端接口 |
| `api/`、`web/` | 种子接口、任务接口、实验平台页面 |
| `experiments/` | 预先登记的扫描与训练后独立测量 |
| `tests/` | 元数据、接口、模型推理和梯度验证 |
| `docs/`、`results/` | 报告、科研图表、数据和来源记录 |

```bash
python3 -m unittest discover -s tests -p test_interfaces.py -v
python3 -m unittest discover -s tests -p test_learning.py -v
make -C vendor/smart test
make -C vendor/deep test
```

原始课程程序源于 [myliang/yet-another-bt](https://github.com/myliang/yet-another-bt)，前期课程工程见 [ttorrent-training](https://github.com/CAiQ0506/ttorrent-training)。保留第三方来源与代码中的原有声明。
