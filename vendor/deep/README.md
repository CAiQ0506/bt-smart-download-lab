# 神经网络先验与在线反馈客户端

本目录在 `vendor/smart` 的相同 I/O、请求和校验路径上，增加神经网络收益先验接口。不是用预测值模拟下载。

```bash
make -C vendor/deep -j2
python3 scripts/deep_download.py path/to/input.torrent --profile uniform
```

`models/priors.py` 执行实际 MLP 推理，把每个合法候选的预测字节速率写入文件。下载角色为六个线程档位；上传角色在固定预测线程与乐观槽的条件下，对普通槽给出先验。

```text
threads  1  6500000
threads  2  6650000
threads  4  6700000
```

上例仅说明输入格式，数值不是实测结果。实际运行使用训练权重生成该文件。

`load_neural_priors()` 检查字段、档位、顺序、重复、数值范围和有限性，初始化收益估计并选择预测峰值 98% 范围内的较小档位。随后使用真实载荷反馈，沿用 EWMA 与 ε-greedy 更新决策。原在线内核的“先逐一校准”因此可以被有依据的起点替代，但预测不被当作事实。

核心改动：

- `smart_main.c` 接受 `--neural-priors`。
- `smart_policy.c` 校验和载入先验，初始化当前档位。
- `smart_engine.inc` 从策略给出的真实起始线程数创建工作线程。

`SMART_NEURAL_PRIOR` 记录载入的预测，`SMART_STATE` 记录实际执行情况。两种日志明确区分。模型缺失或范围不支持时由 Python 入口退回 `vendor/smart`。

完整原理、独立实测和限制见项目根目录 README 及课程报告。底层课程代码源于 `myliang/yet-another-bt`，保留原始声明。
