# 智能下载客户端

在 Ubuntu 中运行：

```bash
make -j4
make test
./ttorrent --threads auto --regular auto input.torrent
./ttorrent --threads 1 --regular 6 --optimistic 1 input.torrent
./ttorrent --threads auto --regular auto --priority-file priorities.tsv input.torrent
```

优先级文件每行是 1～7 的整数、一个制表符和种子中的文件相对路径。全部文件仍会下载，权重只改变优先顺序。

普通非阻塞名额控制本机给对端上传的许可；它与远端给本机的下载许可、套接字 O_NONBLOCK 和 pthread 数量分别管理。固定探索名额默认 1 个，普通名额不包含它。自动普通名额候选为 1、2、4、6、8，线程候选为 1、2、4、8、12、16。先取得样本，再用 EWMA 与 ε-greedy 更新，采用最高估计吞吐 95% 的最小档位。候选和窗口是工程参数，不能保证任意网络下全局最优。

smart_engine.inc 使用 Peer 短时领取，busy 标记确保一个套接字一次只有一个 I/O 所有者；工作线程在共享锁之外处理网络收发，控制线程真实创建或回收 pthread。smart_policy.c 管理反馈学习、授权、块所有权、稀缺优先、文件权重和切片窗口。控制器统计实际 send 完成的 PIECE 载荷，而不是发送队列长度。

切片至多 16 KiB，窗口按观测速率与响应延迟在 4～16 间变化。跨文件 piece 取重叠文件的最高权重，空文件不提升邻块权重；相同重要性、稀缺度下优先接近完成的文件。普通下载不做推测性重复请求，故障后的必要重传另计。

完成 piece 后先同步本次新增块覆盖的数据文件，再同步临时位图并重命名。启动重新校验已有位图，SIGINT/SIGTERM 会保存断点。--checkpoint-all 恢复每块同步全部文件的对照路径。当前实现保留课程的 HTTP Tracker、compact IPv4 与 BitTorrent v1 范围，一进程一个会话。

详细研究见交付目录的智能下载研究材料。正式参数实验共 129 次，原始测量版本快照保留在 D:/BT智能下载研究/measured-source。发布版另补空文件权重及零长度查询区间的边界防御，已核验不改变本次 80 文件和 397 文件负载的优先级向量；版本摘要在 release-validation.json。边界修补后的暂停续传、损坏数据恢复与公开种子验收另记，不混入正式测速。

历史 .training-patch 是从 basic 复制时保留的基础补丁摘要；智能版完整修改由 patches/smart.patch 相对 basic 记录。可用 tools/prepare_smart.py --destination 新目录 复建，既有目录不会删除或覆盖。
