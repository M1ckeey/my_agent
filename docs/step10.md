# Step 10：个人科研助手与实验工作台

[Step 9](step9.md) 解决了从本地文档中查找证据的问题。这一步把阅读论文、形成假设、记录实验和复核结果放到同一个工作台里，同时完善研究图的计算证据、调用日志与评测工具。对应提交 `181eb62`（个人agent改造）。

用一个例子贯穿本步：读完几篇长期记忆论文后，你想验证「把记忆容量从 128 增大到 256，能否提升 VLN 的成功率？」。论文提供假设，实验记录保存自己的观测，评测脚本则衡量助手完成研究任务的表现。三类信息各有来源和存储位置。

## 1. 先运行工作台

在项目根目录安装依赖并启动服务：

```powershell
python -m pip install -r requirements.txt
python web_app.py
```

打开 [知研工作台](http://127.0.0.1:8787)。模型沿用项目根目录的 `.env`，需要 `LLM_API_KEY`，可通过 `LLM_BASE_URL`、`LLM_MODEL` 选择支持工具调用的兼容模型。没有密钥时仍能编辑、对比和导出实验。修改环境变量后需重启。

```text
浏览器 web/index.html
├── 对话 web/app.js → /api/chat → run_agent → 工具注册表
│                                      ├── load_skill → skills/
│                                      └── research_mcp → 本地 stdio 服务
└── 实验 web/lab.js → /api/experiments → SQLite
                                       └── 用户确认 → 飞书 MCP 写入进程

终端 main_graph.py → plan → research → critic → write → validate
                               ↑          │
                               └─ revise ─┘
```

[web_app.py](../web_app.py) 用 FastAPI 提供静态页面和接口，无需独立的前端构建过程。主页显示当前模型、技能和配置过的 MCP 服务。配置存在不代表远端已经授权，实际连接要单独验证。

| 接口 | 行为 |
| --- | --- |
| `GET /api/info` | 返回模型名、密钥是否存在、技能说明和服务名，不返回密钥值 |
| `POST /api/chat` | 接收问题、可选技能和历史，完成后一次返回正文、渲染结果、工具名、来源和 Token |
| `GET /api/zotero/status` | 检查桌面客户端的本地 API |
| `GET / POST /api/experiments` | 获取列表或新建记录 |
| `PUT / DELETE /api/experiments/{id}?version=N` | 按版本修改或删除，旧版本返回 409 |
| `POST /api/experiments/preview` | 渲染正文，禁用原始 HTML 与图片，不写数据库 |
| `GET /api/experiments/{id}/feishu` | 查看本地关联、配置状态与已发布版本 |
| `POST /api/experiments/{id}/feishu?version=N` | 发布指定的已保存版本 |

对话用浏览器本地存储，追问最多携带最近四轮成功问答，拼接后截取末尾 12,000 个字符。单个工作台进程一次只运行一个模型任务，忙时返回 409。写请求会检查来源和 `X-Workspace: research` 请求头。当前服务仅供本机单用户使用，不能依靠这些检查做公网身份认证。

## 2. 用 Skill 明确研究步骤

在网页选择「文献综述」，输入「比较 VLN 长期记忆方法，列出数据集、评价指标和可复核来源」。显式选择时后端把技能正文加入本轮任务。自动模式下，模型先看到技能目录和简介，再决定是否调用 `load_skill`。两种路径都可以用现有的 arXiv、网页和本地 RAG 工具取证。

- [literature-review](../skills/literature-review/SKILL.md) 组织检索词、去重、证据表和研究空白，区分摘要、全文与推断。
- [paper-reading](../skills/paper-reading/SKILL.md) 按主张、证据位置、对照组和混杂因素拆解论文，再给出最小复现实验。

新增流程时，在 `skills/ablation-plan/SKILL.md` 写入如下内容即可：

```markdown
---
name: ablation-plan
description: 根据论文的主要主张设计单变量消融实验
---
1. 找出需要验证的主张和原文依据。
2. 固定数据划分、训练预算和种子，只改变一个模块。
3. 写出指标、重复次数，以及什么结果会推翻假设。
```

[工具注册表](../tools/__init__.py) 生成模型工具声明时读取目录。[加载器](../tools/research.py) 要求目录名与 YAML 的 name 一致，名称限 1–64 个小写英文字母、数字或短横线，单文件上限 32 KiB。正文按文字读取。新增后刷新网页或开启新任务。只安装可信流程。

## 3. 用 MCP 连接文献和文档

`research_mcp` 的调用顺序是先列服务，再查工具的输入结构，最后执行。以下命令使用仓库中的样本，在当前 PowerShell 会话中验证真实 stdio 通信，不需要模型密钥。

```powershell
$env:MY_AGENT_MCP_CONFIG = (Resolve-Path .\mcp/mcp.example.json).Path
python -c "from tools.research import research_mcp as m; print(m()); print(m('library')); print(m('library', 'search_papers', {'query':'Transformer'}))"
```

结果应包含示例条目 `1706.03762`。这个环境变量会覆盖同名的 `.env` 配置，关闭该测试终端后再从新终端启动工作台即可恢复。样本数据和服务分别见 [papers.json](../mcp/examples/papers.json)、[library_server.py](../mcp/examples/library_server.py)。

每次调用独立启动本地进程，初始化客户端、检查服务工具白名单，再查询或执行。普通 MCP 请求超时为 30 秒，工具结果超过 16,000 字符会截断。只配置受信任的程序，服务进程具有本机用户权限。[子 Agent](../agent/subagent.py) 也能加载技能和使用 MCP，执行前再次检查子任务工具集合，避免递归委派。

### Zotero 个人文库

打开桌面客户端，在设置的高级选项启用本地 API。在 `.env` 中加入 `MY_AGENT_MCP_CONFIG=mcp/mcp.zotero.json`。重启后点击「MCP 服务」检查连接。若返回 403，先检查本地 API 开关。

[Zotero 服务](../mcp/zotero_mcp.py) 只访问本机个人文库。`search_papers` 按题名、作者或年份查找，最多返回 10 条。`get_paper` 按条目 key 获取摘要与标签。它不读取 PDF 全文，也不修改文库。检索结果可能随对话发给模型。自定义服务配置见 [科研助手指南](research-assistant.md)。

## 4. 把研究假设写成可对比的实验

在「实验记录」新建一条基线。正文可以插入标题、加粗、列表、待办、表格和代码块，支持切换 Markdown 预览。模板包含研究假设、环境与版本、运行命令、实验观察和后续任务。写命令时建议附上代码提交号、数据划分和随机种子。

以下是用于检查界面的虚构记录。分别在参数和结果指标输入框中逐行填写同名字段。

| 字段 | 基线 | 复制后的实验 |
| --- | --- | --- |
| 项目 | VLN | VLN |
| 参数 | `memory_size = 128` | `memory_size = 256` |
| 参数 | `seed = 42` | `seed = 42` |
| 结果指标 | `SR = 62.5%` | `SR = 64.0%` |
| 结果指标 | `SPL = 54.0%` | `SPL = 53.2%` |

1. 保存基线，再打开并选择「复制为新实验」。项目、设置与参数沿用，日期更新为当天，状态回到计划中，正文、指标和结论清空。
2. 只改变记忆容量。训练在自己的环境中执行，完成后回填结果。用关键词、项目或状态筛选，勾选 2–4 条记录对比。工具按每行第一个等号、英文冒号或中文冒号拆分字段，缺失值显示为横线。
3. 示例中 SR 提高 1.5 个百分点，SPL 降低 0.8 个百分点。把权衡和待验证的原因写进结论，再用多个种子复查。页面按字段对齐文本，不自动换算单位或判断显著性。

[experiments.py](../experiments.py) 用 SQLite 保存记录和版本号。旧记录缺少正文时按空字符串读取。两个标签页同时编辑时，后保存的一方若拿着旧版本，会收到冲突提示。先导出当前编辑内容，再刷新核对。Markdown 导出可包含未保存的输入。

Windows 数据库为 `%LOCALAPPDATA%\Zhiyan\experiments.sqlite3`，其他平台默认在 `~/.local/share/Zhiyan/experiments.sqlite3`。需要备份时，关闭服务再复制文件。清除浏览器对话不影响实验记录。

## 5. 将指定版本发布到飞书

按 [飞书配置指南](feishu.md) 设置 `FEISHU_APP_ID`、`FEISHU_APP_SECRET` 和 `FEISHU_FOLDER_TOKEN`，并授予应用对目标目录的编辑权限。飞书服务和 Zotero 可以同时启用。

- **发布**：保存并重新打开实验，确认「同步到飞书」。独立写进程读取指定编号与版本，首次创建文档，此后将完整版本追加在同一文档末尾。整个实验的字段都会发往飞书，确认前检查目录成员与内容。
- **重试**：[飞书服务](../mcp/feishu_mcp.py) 在建文档后保存关联，分批追加内容，按文档、版本与批次生成幂等标识。成功发布的同一版本会跳过。创建请求中断时仍应先核对云端目录，避免重复建文档。
- **读取**：向助手明确提出「读取飞书实验 #1 的最新结论」。普通模型工具只开放 `read_experiment`，读取已关联文档末尾最多 6,000 个字符。正文可能进入模型上下文。
- **边界**：标题和列表转换为文档块，复杂格式部分保留 Markdown 文本。飞书手动修改不会回写 SQLite，删除本地记录也不会删除云端文档。

## 6. 让研究过程可以复核

这部分改动针对 LangGraph 研究流程和固定题集评测。网页里的实验成绩与助手自身的评测数据分开保存。

| 改动 | 如何复核 |
| --- | --- |
| 计算证据 | [上下文管理](../agent/context.py) 优先保留计算结果，不将不同表达式按同一来源合并。[报告节点](../agent/langgraph/lg_nodes.py) 为有效计算生成稳定的 `calculator:` 标识，保留表达式与结果。计算记录用 `calculation` 区别于文献引用。 |
| 反思记录 | [研究图](../agent/langgraph/lg_builder.py) 在 `reflection_log` 记录轮次、信号、路由、预算、深度、Token 和证据数。判断停止原因时同时看 `budget_exhausted` 与 `critic_invoked`，避免把预算耗尽算成主动停止。 |
| 模型调用日志 | [telemetry.py](../agent/telemetry.py) 通过上下文变量把每道题的日志传入子任务线程。每次外层尝试追加一行，记录耗时、状态、错误类型与用量。调用日志不写提示词、回答、密钥或异常正文，但原始评测产物另含报告和材料。 |
| Token 与费用 | [tokens.py](../eval/tokens.py) 汇总所有已记录尝试，包括失败和重跑。缓存输入不重复累加，缺失用量不当作零。研究状态的预算计数另列。按价格估算费用使用可选的 [cost.py](../eval/cost.py)，默认评分无需价格表。 |
| 人工复核与比较 | [workflow.py](../eval/workflow.py) 生成逐题证据包、复核草稿、可读摘要和跨版本比较。[score.py](../eval/score.py) 整合 Token 统计，区分缺失与已测。 |

### 复核一次评测

首条命令会实际调用模型和工具，可能产生费用。已有运行产物时，直接把 `$run` 指向对应目录，跳过运行命令。

```powershell
$run = "eval/results/step10_trial"
python eval/run.py --output-dir $run --limit 2
python eval/tokens.py --run-dir $run
python eval/workflow.py prepare --run-dir $run
```

在 `review_drafts/` 阅读报告、引用与原始证据，逐项填写覆盖判断、来源存在性、引用忠实性和复核人。确认完成后把对应 JSON 放进 `review/`，再运行：

```powershell
python eval/score.py --output-dir $run
python eval/workflow.py render --run-dir $run
```

检查 `tokens.json`、`summary.json` 与 `summary.md`。有可比基线后再使用 `compare`，要求题集版本、指标版本和题目 ID 集一致。只有两边都测得的数值才计算差异。详见 [评测流程](../eval/README.md) 和 [指标口径](../eval/metrics.md)。

## 7. 验证

在未配置个人飞书凭据的测试环境里，从项目根目录运行：

```powershell
python -m unittest tests.test_research_extensions tests.test_zotero_local tests.test_workspace_web tests.test_experiments tests.test_feishu_docs -v
python -m unittest tests.test_calculator_evidence tests.test_runtime_logs tests.test_eval_tokens tests.test_eval_cost tests.test_eval_workflow -v
```

第一组覆盖技能加载、示例 MCP 子进程、文库工具、工作台、实验版本冲突和飞书模拟接口。第二组覆盖计算证据、日志、Token、费用与评测复核。通过本地测试后，真实 Zotero 和飞书仍需在已授权环境中分别验证。新增文档后运行 `python -m rag.index build`，让本地检索包含本步内容。

[返回项目首页](../README.md) · [上一步：本地文档 RAG](step9.md) · [下一步：arXiv 论文日报与 MCP 目录整理](step11.md)
