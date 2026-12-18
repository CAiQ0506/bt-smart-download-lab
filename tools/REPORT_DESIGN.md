# 研究报告与科研图表复建

绘图读取已有正式实验，既不启动测速也不改写原始 JSON 或日志。统计口径为三轮中位数、最小到最大范围和全部观测点，上传重新限定为客户端创建后的 7.5 秒接收窗口。代表轨迹按全量完成时间居中的一轮选择，不平滑。图中字体使用宋体。

在具备 matplotlib、numpy、Pillow、python-docx 和 lxml 的 Python 环境中运行。绘图脚本可自动找到 Windows 或 WSL 中的宋体，也可用 `--font` 指定字体文件。`--packages` 仅在依赖位于额外目录时需要。

```bash
python tools/redesign_smart_figures.py --study /path/to/formal-study \
  --output /path/to/figures-redesigned --font /path/to/simsun.ttc
python tools/redesign_smart_report.py --source-root /path/to/study-materials \
  --figures /path/to/figures-redesigned --output /path/to/report.docx
```

source-root 中需要研究结果.json 以及 report-source-base.json（或原始 report-content.json）。本机完整研究位于 D:/BT智能下载研究，交付版元数据也保存在代码的 results/smart-study 中。

Word 文档采用 A4、宋体、黑色文字、三线表和无页眉布局。图片使用实际印刷宽度 16.6 cm，设置独立行高，避免固定正文行高裁掉行内图片。大段标题通过段前分页控制，不插入会溢出为空页的独立分页段落。修改后应在办公软件中重新排版并逐页检查。
