# 复核第一阶段测试

[完整报告](../report/content_report.md) · [图文摘要](../report/content_report.pdf) · [提示词对照](prompts/README.md)

## 复核单页内容

三个讲稿分别用于检查数字、因果关系和访问限制。后两份为模拟材料。打开 [图表讲稿](work/W2/S1.txt)，对比 [原提示生成的大纲](work/W2/S1-A/outline.json)、[追加规则后的大纲](work/W2/S1-B/outline.json) 与 [人工校订示范](work/W2/S1-D/outline.json)。示范稿不计入模型成绩。

在本目录运行以下命令，只打印复核提醒。检查脚本仅依赖 Python 3 标准库，不调用外部服务。

```sh
python -X utf8 work/check_content.py --source work/W2/S1.txt --outline work/W2/S1-B/outline.json
```

可将命令中的两处 S1 一起替换为 S2 或 S3。省略参数会根据两轮大纲重写 [全部提醒](work/alerts.csv) 和 [标题串读](work/ghost-deck.md)，建议在副本中操作。数字写法不同也会触发提醒。两条否定词规则只针对已观察到的反例。

## 比对两轮结果

基线 `9850eb7`，classic 主题，Qwen3-4B Q4_K_M，温度 0，随机种子 42。首轮与复测加载的 GPU 层数不同。两轮使用同一批讲稿，不能当作两批独立样本。

| 核查内容 | 证据 |
| --- | --- |
| W2 首轮与复测 | [逐份指标](work/metrics.csv) · [逐页记录](work/pages.csv) · [汇总](work/summary.json) |
| 只生成标题与首答兼容性 | [24 个标题](work/titles-C.csv) · [首答结果](work/messages-validation.json) |
| W3 页面高度 | [修正前](work/W3/before/powerpoint.json) · [修正后](work/preview/powerpoint.json) |
| W3 导出及解析 | [返回码与用时](work/W3/results.json) · [另存结果](work/W3/reader.json) · [依赖版本](work/W3/versions.json) |
| W4b 容量和边界预警 | [mdslide](work/W4b/mdslide.json) · [Marp](work/W4b/marp.json) |

共 21 次本地推理，响应上报合计 29,101 tokens，含缓存部分。未调用付费模型。完整 DeepPresenter 在 Windows 上启动失败，未测自动看图与改稿的成本。两份 HTML 是故意制造的错误输入，用于验证几何检查的能力边界。

分支保留报告、核查脚本和复核所需的样本与指标。安装日志、模型原始请求和响应、运行环境及依赖安装脚本均未纳入。
