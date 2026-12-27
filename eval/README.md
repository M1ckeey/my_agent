# Research Agent 评测计划

[LoomBench · 科研证据核查评测与逐题结果](loombench.md)

本目录用于保存固定题集、评测脚本和评测说明。**8 道题目已获用户审核保留并完成首次试跑；预期子问题与参考说明仍待逐项校准，正式基线尚未建立。**首轮结果与局限见 [首轮评测记录](first-evaluation.md)。现有单元测试验证代码行为；这里规划的评测用于衡量真实研究任务的输出质量。运行轨迹的约定见 [Harness 文档](../docs/harness.md)。

固定题目的入选条件、首批覆盖范围和人工校准步骤见 [题集选题规则](dataset-selection.md)。审核过程见 [研究题目候选](dataset-candidates.md)；当前题目和审核状态分别见 [dataset.jsonl](dataset.jsonl)、[dataset-meta.json](dataset-meta.json)。

**下一轮按 [七项评测指标](metrics.md) 逐题和汇总报告**；其中无法同口径计算的项须写明 `pending_review`、`not_applicable` 或 `unavailable`，不得填 0 或借用首轮的代理指标。

## 目标与边界

- 首先回答：任务能否完成、预期子问题是否有材料、引用是否能追溯到材料、运行消耗是多少。
- 把「来源存在」「报告内容与 finding 文本相符」「论断得到事实支持」分开记录。当前 Validator 主要完成前两类机械检查，不能把 `citations[*].supported` 直接称为事实准确率。
- 使用当前的 `ResearchState`、`ResearchFinding`、`run_id` 和 `thread_id`；评测先作为图运行结果的消费方，不为评分改动主流程的路由。
- 第一阶段不依赖 RAG、向量数据库或额外 LLM 裁判。加入这些能力后再扩展相应指标。

## 目录规划

```text
eval/
├── README.md                 本流程说明
├── dataset-selection.md      题集选题与校准规则
├── metrics.md                下一轮七项指标契约
├── dataset-candidates.md     选题与审核记录
├── dataset.jsonl             已审核题目；标注待校准
├── dataset-meta.json         题集版本与审核状态
├── run.py                    运行题集并保存原始产物
├── score.py                  从原始产物计算保守指标
├── first-evaluation.md       首轮试跑结果与问题
└── results/                  每次评测的原始产物与汇总；不入库
```

`results/` 已加入 `.gitignore`，需要长期保留的匿名化基线再单独选择入库。评测运行不得把数据库连接串、API Key 或完整内部消息写入产物。

## 阶段一：建立固定题集

1. 先选 5–10 个主题，覆盖事实梳理、方案对比和需要指出信息不足的题目；稳定后扩至约 20 题。时间敏感题须记录评测日期或明确时点。
2. 每题保存稳定 `id`、`topic`、`category`、`expected_subquestions` 和人工核对的 `reference_notes`。参考材料用于人工复核，不能要求系统必须引用某个固定网址。
3. 记录题集版本和标注日期。修改题目或预期答案时升级版本，不把不同版本的分数混作同一条趋势。

示意记录（字段和措辞在实现前可调整）：

```json
{"id":"q001","topic":"比较 PostgreSQL 与 SQLite 在本地研究工具中的适用场景","category":"方案对比","expected_subquestions":["部署和维护成本","并发写入与持久化需求"],"reference_notes":["人工核对官方文档中的能力边界"]}
```

## 阶段二：运行并保存原始产物

1. 逐题启动一次独立研究，使用新的 `thread_id`；固定本轮模型、提示词、预算和工具配置。真实 API 运行与使用假服务的自动化测试分开。
2. 每题结束即保存 `raw/<id>.json`：题目 ID、`run_id`、`thread_id`、状态、错误、报告、子问题、`raw_findings`、压缩后的 findings、引用校验结果、研究步数、token 用量及报告路径。失败和中断也要留记录。
3. 保存本轮 `manifest.json`：题集版本、代码修订、模型与配置、运行时间、成功／失败题数。若工作区有未提交改动，记录这一事实，避免把不同代码的结果误作同一基线。
4. 重跑时按题目 ID 检查原始产物；只跳过确认完整的题目。缺失或损坏的产物要重新运行，不静默当成零分。

这一步只负责采集，不产生质量结论。单题任务的 LangGraph checkpoint 用于研究中断恢复；`raw` 文件用于评测复算，两者职责不同。

## 阶段三：离线评分与人工复核

`score.py` 只读取已保存的 `raw` 与同版本题集，汇总为 `summary.json`。更改评分规则时可重算，不必再次调用研究 Agent。下一轮的七项指标、计算公式、缺失口径和入门条件以 [指标契约](metrics.md) 为准；逐题评分产物与人工复核记录仍需补齐。

评分失败应标为 `partial` 或 `failed` 并说明缺失指标；不能将「没有算出」写成 0 分。RAG 接入后再启用有 gold 检索目标的检索命中率，避免当前没有知识库却报告 RAG 指标。

## 阶段四：建立基线与比较改动

1. 首轮运行留存逐题结果、汇总和人工复核记录，作为基线；同时列出已知失败案例。
2. 改模型、提示词、压缩策略或 Critic 后，使用**同一题集和同一评分口径**重跑，逐题比较覆盖、引用、消耗及失败原因；配置不同处必须列明。
3. 网络检索和 LLM 输出会波动。分数改善先视为观察结果，不能仅凭一次运行宣称改动有效；优先复核变化最大的题目，必要时重复运行。

## 第一批实施任务与完成标准

1. 建立人工校准的 5–10 题 `dataset.jsonl`，并为题集校验写小型测试。
2. 实现运行器的逐题 `raw` 保存和断点跳过；用可注入的假 Planner／Researcher 验证产物结构，再单独运行真实题目。
3. 实现不依赖 LLM 的完成率、来源可追溯率与消耗统计；人工标注子问题覆盖和论断支持。
4. 生成首份逐题评分和汇总报告，明确写出有效题数、未计算项、人工样本及局限。完成后再决定是否加入 LLM 裁判和更大的题集。

本计划对应 [TODO.md](../TODO.md) 中的 Harness 与固定主题评测待办。

## 离线复核与版本对比（2026-12-09）

在项目根目录运行。以下离线命令不调用模型 API：

```powershell
python eval/workflow.py prepare --run-dir eval/results/<run>
python eval/score.py --output-dir eval/results/<run>
python eval/workflow.py render --run-dir eval/results/<run>
python eval/workflow.py compare --baseline eval/results/<before> --run-dir eval/results/<after>
```

`prepare` 在 `review_drafts/` 生成纯报告、证据材料和 JSON 模板，不覆盖已有 JSON 草稿。填写 reviewer、每条引用的 exists/faithful 与判断理由、coverage_checks 后，将完整 JSON 复制到该轮 `review/`。模板中的 null 必须替换为布尔值；预期子问题仍须独立人工校准，不能只为出分修改 annotation_status。模板绑定 raw 哈希，报告重跑后旧复核不能继续使用。重新生成草稿时请先将旧草稿另存，再删除对应草稿文件。

`render` 生成 summary.md；`compare` 生成 comparison.json，只对题集版本、指标版本、题目 ID 集一致的结果比较。只有两边都 measured 的数值才计算差值；比例差乘 100 才是百分点。比较仍需核对模型、预算、工具与审核者差异，不代表统计显著性。旧产物没有题集内容哈希，所以相同版本仍需确保题集内容未被修改。

真实研究运行继续使用 run.py（会调用模型及搜索 API）：

```powershell
python eval/run.py --output-dir eval/results/<new-run> --limit 2
python eval/run.py --output-dir eval/results/<new-run>
python eval/run.py --output-dir eval/results/<new-run> --retry-failed
```

默认不重跑已结束的任务；显式 --retry-failed 只重试 failed，并在 attempts/ 保留原产物。修改模型或预算应建立新运行目录。--limit 是试跑，当前评分仍以完整 8 题为分母并显示缺失题，不能作为全量成绩。未完成标注和复核前，结果仍属于试跑而非正式完整基线。

## 运行日志（2026-12-09）

新运行的 raw 中保存 reflection_log：每次经过 Critic 节点的时间、轮次、原始 signal、实际 route、是否调用 Critic、预算触顶标志、研究深度、内部 token 和材料/补查数量。预算触顶的节点访问也计为一轮，但 critic_invoked=false；轮次不等于 LLM 调用次数。checkpoint 会保留这份列表。

eval/run.py 自动在 logs/<题目ID>_<thread_id>.jsonl 保存模型调用元数据，包括模型、外层尝试序号、耗时、成功/失败、错误类型以及服务端返回的输入/输出/总 token。子 agent 线程继承同一日志上下文，任务之间隔离。日志不包含 prompt、回答、API Key 或异常正文。每行即时追加，失败重跑使用新的 thread_id 文件。

当前限制：SDK 内部重试不可见；流式失败后的已消费用量可能未知；服务商未返回 usage 时字段为 null。日志暂未请求强制 stream usage 选项，以保持已有兼容端点行为；服务端默认不返回用量时仍缺失。金额、缓存用量及职责分桶尚未实现，不能将该日志直接当作完整账单。CLI 直接运行目前只在状态中保留 Critic 日志，模型 JSONL 日志由评测运行器启用。旧运行不会补造日志，score.py 对新 reflection_log 可计算 Critic 节点轮数，费用状态仍保持 partial。

## 历史可选工具：模型费用记录（已退出默认流程）

`agent/llm.py` 默认请求流式 usage；不支持 stream_options 的兼容服务请设置 `LLM_INCLUDE_USAGE=0`（缺失用量仍标未知，不估算）。日志新增缓存输入计数，支持 prompt_tokens_details.cached_tokens 与 prompt_cache_hit_tokens。成功请求缺输入或输出用量、缓存阶梯价格缺缓存计数、模型未配置价格、失败请求无法获取用量，都会标记未计费。

创建自己的 prices.json，格式如下（下面是虚构测试单价，必须替换，不能作为真实报价）：

```json
{"currency":"CNY","as_of":"2026-12-09","source":"填写实际渠道价格来源","models":{"你的精确模型名称":{"input_per_million":2,"output_per_million":8,"cached_input_per_million":1}}}
```

所有单价均为每百万 token、同一币种。若供应商明确所有输入统一价格，省略 cached_input_per_million。当前只支持固定单价和缓存输入折扣；分时、上下文长度阶梯、缓存写入附加费、套餐及搜索费用未覆盖，不得套用不适合的价表。

```powershell
python eval/cost.py --run-dir eval/results/logging_v1 --prices prices.json
python eval/score.py --output-dir eval/results/logging_v1
python eval/workflow.py render --run-dir eval/results/logging_v1
```

首次计算冻结 pricing.snapshot.json，后续拒绝不同价格覆盖；生成 costs.json 的逐题和整轮费用，汇总包含 logs 中所有尝试（含失败重跑）。已知费用 known_amount 始终单列；不完整时 amount/value=null。没有日志不等于免费。score.py 检测价格快照后重新汇总费用，写入 summary 的 token_cost 和 llm_costs；逐题七项旧 token_cost 仍保留内部计数，实际金额请查看 llm_costs.per_question。这里的 measured 只表示已记录调用可按价表计算，不等于服务商账单完整：SDK 隐藏重试、未返回用量的失败、搜索服务等费用无法据此确认。原始日志保留，可离线复算；无需再次调用 agent。


## 当前默认：Token 消耗（无需价格配置）

按用户选择，第五项改为 token_consumption，指标版本升级为 v4-tokens-2026-12-09。默认评分不读取价格、不生成费用、不需要提供单价。历史 cost.py 仅作为可选工具保留。

```powershell
python eval/score.py --output-dir eval/results/<run>
python eval/workflow.py render --run-dir eval/results/<run>
# 只查看消耗时：
python eval/tokens.py --run-dir eval/results/<run>
```

生成 tokens.json，分别给出 input_tokens、output_tokens、cached_input_tokens、total_tokens 已知小计和各字段有用量的调用数。缓存输入包含在输入中，不额外相加；总量缺失但输入和输出齐全时可相加推导，并记录推导次数。汇总包含 logs 中所有尝试（包括重跑）；失败和用量缺失会让完整总量为 null，已知小计继续展示。summary.json 的逐题与汇总使用同一口径；全题集缺日志时汇总标 partial/unavailable。没有日志不代表零消耗。SDK 隐藏重试不在统计范围内。

旧版本 summary 不能直接与新版比较，应使用同一新版评分器重算；缺日志的历史轮次仍无法恢复完整用量。
