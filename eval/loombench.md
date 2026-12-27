# LoomBench · 科研证据核查评测

[逐题证据](budget100-evidence.json) · [交互报告](loombench.html) · [合成题集](fixtures/budget100/dataset.jsonl)

固定 DeepSeek V4 Flash，每题累计输入输出 16,000 Token，最多 5 次请求。预算参考旧实验选定，在相同题型的新数据上验证。两组均按剩余预算提前收尾，超预算判失败。

基础 ReAct 全量注入 40 条记录，解决 73/100。Loom 按索引读取并使用专项 Skill，解决 97/100。每题平均 Token 增加 6.3%，总用量除以成功题数从 14,521 降至 11,616，降低 20%。基础组全部在第二轮提前作答，未调用计算器，结果受预算策略影响。

运行 `python -B -m eval.budget100_score --html` 离线复评。运行 `python -B -m eval.budget100 --live` 需配置测试 PostgreSQL 和模型额度。
