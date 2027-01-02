<p align="center"><img src="docs/assets/loom-weave-3dd90a4d.png" width="100%" alt="Loom — Weaving Ideas into Discovery. 编织思绪，探索未知。"></p>

<p align="center"><strong>一个能够持续感知研究领域动态、理解个人科研知识、辅助实验决策并积累研究经验的个人科研智能体。</strong></p>

<p align="center">
  <a href="https://m1ckeey.github.io/my_agent/?demo=1"><strong>▶ 在线体验 Loom 工作台</strong></a> ·
  <a href="https://m1ckeey.github.io/my_agent/replay.html">真实运行回放</a> ·
  <a href="#快速开始">快速开始</a> ·
  <a href="docs/paper-digest.md">论文日报</a> ·
  <a href="#研究工作流">研究工作流</a> ·
  <a href="#可选集成">可选集成</a> ·
  <a href="#开发与评测">开发与评测</a> ·
  <a href="#学习路线">学习路线</a>
</p>

在线体验版可收藏论文、编辑项目与记忆、对比实验。数据仅保存在当前浏览器。自由输入用于本地检索，示例展示预设导读和真实历史任务，不调用在线模型。

## 选择入口

| 我想做什么 | 从哪里开始 | 得到什么 |
| --- | --- | --- |
| 追踪 VLN 论文 | 网页侧栏 → [论文日报](docs/paper-digest.md) | 昨日公告、可选模型中文导读、Markdown 归档与可选 PDF |
| 讨论研究问题、精读论文、继续追问 | `python web_app.py` | 网页对话、工具调用、来源和 Token 统计 |
| 记录一次训练或消融实验 | 网页顶部 → 实验记录 | 可搜索的实验文档、指标对比和 Markdown 导出 |
| 在终端执行一个任务 | `python main.py "问题"` | 工具执行过程和回答 |
| 系统调研一个主题 | 网页顶部 → 运行 → 深度研究 | 拆分后的子问题、证据与 `reports/` 下的 Markdown 报告 |

## 长期记忆

「记忆」页只管理核心记忆。普通笔记请从「工作台设置 → 管理按需笔记」审核和编辑。核心记忆合计最多 1200 字。普通对话启动时加载最近更新的 50 条已生效笔记索引（标题和摘要，缺少标题时使用正文前 16 字）。模型可在执行中调用 `memory_read`，每次最多读取 5 条正文。恢复时沿用原索引，修改、归档或删除后的旧编号无法再读取，已有快照和历史不变。深度研究保留关键词匹配，最多 5 条。

以「请记住」开头的简短陈述会通过本地规则生成候选。其他至少 12 字的普通提问完成后，默认额外调用一次已配置的模型，发送本轮问题前 3000 字及回答前 1500 字，可能产生费用。检测到常见密钥标记时跳过。设置 `LOOM_REFLECTION=0` 并重启可关闭后台提炼。后台任务随服务进程退出可能丢失。模型候选只进入「待确认」，请检查标题、摘要和正文再启用。共享数据库的工作台共享记忆。

长期记忆保存在 PostgreSQL 的 loom_memories 表，审核通过后才参与跨会话召回。

## 快速开始

### Docker 一键部署

安装并启动 Docker Desktop（Linux 容器）或 Docker Engine 与 Compose v2。在项目根目录运行：

```bash
docker compose up --build -d
```

打开 [http://127.0.0.1:8788](http://127.0.0.1:8788)。首次启动自动初始化 PostgreSQL 和文档索引。无需安装 Python 或单独建库，不配密钥也能管理项目与实验。首次构建需要访问镜像仓库和 PyPI。

- 对话需要在根目录 `.env` 设置 `LLM_API_KEY`、`LLM_MODEL`、`LLM_BASE_URL`。修改后运行 `docker compose up -d`。可用 `LOOM_PORT` 修改本机端口，日报时区 `TZ` 默认 Asia/Shanghai。
- `docker compose ps` 查看健康状态，`docker compose logs -f web` 查看日志，`docker compose down` 停止并保留数据。**不要加 `-v`，否则会删除数据库、研究报告、工具输出及日报文件卷。**
- Docker 使用独立的 PostgreSQL，覆盖 `.env` 中的 `RESEARCH_DATABASE_URL`，不会自动导入原生版数据。数据库禁用网络，仅通过专用 Unix 套接字卷信任本组容器连接，请勿向其他容器共享该卷。工作台仅绑定本机，无登录保护，请勿直接对公网开放。
- 容器里的 localhost 指容器本身。Docker Desktop 访问宿主机模型可在服务允许时使用 `host.docker.internal`。当前 Zotero 集成仅访问回环地址，使用桌面文库请选本机 Python 部署。
- 拉取基础镜像遇到连接问题时，可在 `.env` 中通过 `PYTHON_IMAGE` 与 `POSTGRES_IMAGE` 指定可信镜像源，保持 Python 3.12 slim bookworm 和 PostgreSQL 16 Alpine 版本。

### 本机 Python 部署

先创建 PostgreSQL 数据库，在项目根目录的 .env 配置 RESEARCH_DATABASE_URL，格式为 postgresql://用户:密码@localhost:5432/research。首次启动需有创建 schema 的权限。旧版本升级时先停止工作台，再运行 python migrate_postgres.py --previous-prefix 旧表名前缀（不含下划线），成功后启动。迁移会校验每行数据，保留原文件，重复执行会跳过已导入的数据。新安装无需迁移。

建议使用 Python 3.11 或更高版本。以下命令以 Windows PowerShell 为例。

```powershell
git clone https://github.com/M1ckeey/my_agent.git
cd my_agent
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python web_app.py
```

打开 [http://127.0.0.1:8787](http://127.0.0.1:8787)。**不用模型密钥也能先体验实验记录**。新建实验，填写项目和名称，在正文工具栏插入「实验模板」，保存后就可以从列表重新打开。

要使用模型，在项目根目录创建 `.env`，按自己的服务填写并重启工作台。模型需支持工具调用。下面以 DeepSeek 为例。

```dotenv
LLM_API_KEY=填写你的模型密钥
LLM_BASE_URL=https://api.deepseek.com/v1
LLM_MODEL=deepseek-v4-flash
```

网页搜索另需 `TAVILY_API_KEY`。本地文档检索、Zotero、飞书和 PostgreSQL 可独立启用。不要把真实密钥写入项目文档或提交到 Git。

## 研究工作流

以「长期记忆能否改善视觉语言导航？」为例，可以这样使用 Loom。

### 1. 从文献中提炼假设

在工作台选择「文献综述」，或让助手自动匹配技能。可以直接输入：

> 检索视觉语言导航中使用长期记忆的论文，按记忆表示与检索策略分类。列出数据集、评价指标和来源链接。只读到摘要的论文请单独标注。

找到重点论文后，选择「论文精读」，粘贴原文片段或提供项目内可读取的文本路径，要求助手把每个主张对应到实验、对照组和原文位置。来源链接便于复查，引用是否支持结论仍需回到原文确认。

### 2. 把问题展开成研究报告

在工作台顶部打开「运行 → 深度研究」，输入问题后点击「开始深度研究」。可以离开页面，稍后查看进度、检查点历史和报告。点击「暂停」后，当前节点完成并保存时才会停下。点击「继续研究」从最新检查点接着运行。在工作台发送问题后自动进入「对话」，可以选择历史会话或新建对话。点击「运行记录」查看本会话各轮执行状态，或从「运行」进入全部会话的运行列表。

要让终端与网页共享研究线程，请在 .env 配置 [PostgreSQL](docs/step8.md)，然后运行

```powershell
python main_graph.py "比较视觉语言导航中的长期记忆方法，重点分析相同数据划分下的对照实验" --backend postgres --thread-id vln-001
```

研究图先规划子问题，再调度子 Agent 搜集证据。Critic 判断是否补查，写作节点汇总结果，Validator 检查来源与覆盖。可用 `RESEARCH_MAX_DEPTH` 和 `RESEARCH_MAX_TOKENS` 限制研究预算。跨进程恢复需要 [PostgreSQL checkpoint](docs/step8.md)。

### 3. 记录实验并比较结果

在「实验记录」创建基线，写明数据划分、代码版本、随机种子、运行命令和环境。参数与指标建议每行写一项，下面是演示数据。

```text
参数                 结果指标
memory_size = 128    SR = 62.5%
seed = 42            SPL = 54.0%
```

选择「复制为新实验」，只改一个变量。回填新结果后，勾选 2–4 条记录按名称对齐比较。不同评测协议或单位需要先人工核对。工作台管理实验记录，训练命令仍由你在实验环境中执行。

## 可选集成

| 功能 | 启用方式 | 适用范围 |
| --- | --- | --- |
| 本地 RAG | `python -m rag.index build` | 用 BM25 检索项目 Markdown/TXT，返回文件行号。更新资料后重新建索引。[检索说明](docs/step9.md) |
| 科研 Skills | 在 `skills/<名称>/SKILL.md` 添加流程 | 主 Agent 和研究子任务按需加载。[编写示例](skills/literature-review/SKILL.md) |
| Zotero | 开启桌面端本地 API，设置 `MY_AGENT_MCP_CONFIG=mcp/mcp.zotero.json` | 只读检索题录、摘要和标签，尚不读取 PDF 全文。[连接说明](docs/research-assistant.md) |
| 飞书文档 | 配置应用和目标文件夹，保存实验后打开记录确认同步 | 首次创建文档，后续追加版本。无实时双向同步。[配置说明](docs/feishu.md) |
| 自定义 MCP | 指定受信任的本地 stdio 服务及工具白名单 | 可从 [MCP 目录](mcp/README.md) 的 [示例文库](mcp/mcp.example.json) 开始，按需添加工具。[接入说明](docs/research-assistant.md) |

### 数据保存在哪里

- **网页对话**使用 `RESEARCH_DATABASE_URL` 或 `DATABASE_URL` 连接 PostgreSQL。首次打开会导入当前浏览器、当前地址下的旧历史，导入成功才清理该地址下的旧记录。共享同一数据库的工作台可查看这些历史。追问会携带最近最多 4 轮、合计最多 12,000 字符的历史。
- **项目、实验、飞书关联、论文、笔记、项目记忆、研究归档和日报**统一保存在同库的 loom_workspace schema。PDF 和导出的报告仍保留为文件。
- **研究报告**保存在 `reports/`，评测原始材料位于 `eval/results/`。分享前检查是否含私有资料。
- **普通对话恢复**　在历史对话中打开失败、已取消或中断的任务，点击「继续执行」。取消将在当前模型或工具调用返回后生效。主 Agent 在模型请求前与工具回合结束后覆盖最新快照，单个工具的执行过程由事件日志记录。恢复时创建新的 Run，继承原任务的进度与用量，在「运行 → 会话运行」里可查看各次尝试、停止原因和恢复来源。导入的历史问答单独标注，没有执行轨迹。结果未知的工具需核对后选择跳过或重试。单个模型请求和子 Agent 内部不能从中间恢复，重新请求可能产生费用。没有检查点的旧历史只能查看。深度研究从「运行 → 深度研究」恢复。
- **数据管理**　`loom_chat_runs` 按会话记录运行，`loom_runs` 视图提供统一的运行字段。`loom_run_events` 保存事件，`loom_run_checkpoints` 每个 Run 保留一条最新快照。旧表 `loom_chat_checkpoints` 保留历史数据。快照和事件可能包含未公开材料。工作台设置中清除历史会同时删除这些检查点，保留项目归档和独立的深度研究记录。保护数据库访问权限。
- **网络边界**：工作台只供本机单用户使用。向模型提问时，问题、相关历史和工具返回的材料可能发送给模型服务。仅接入可信 MCP 程序，勿直接将工作台暴露到公网。

## 开发与评测

在 `skills/<名称>/SKILL.md` 的 YAML 头部用 `executor` 指定执行器。省略时默认使用 `react`。声明 `executor: langgraph` 后，在聊天中选择该技能即可启动研究图，示例见[深度研究](skills/deep-research/SKILL.md)。未注册的执行器不会出现在技能菜单中。技能正文作为执行指导，不能指定任意脚本。ReAct 的 `load_skill` 只加载 ReAct 技能。

Loom 用 FastAPI 提供网页服务。普通对话、论文精读和文献综述使用 ReAct，可按需通过 delegate 并行派发子任务。只有在聊天中选择深度研究技能或在运行页发起深度研究时，才进入 LangGraph。查询上限控制研究图的检索次数，每次查询可能调用模型多次。研究报告保存在 reports/。模型通过 OpenAI 兼容接口接入，Zotero 和飞书通过 MCP 连接。

| 模块 | 代码入口 |
| --- | --- |
| 网页与实验存储 | [FastAPI](web_app.py) · [前端](web/) · [PostgreSQL 接口](experiments.py) |
| Agent 与研究图 | [ReAct 循环](agent/loop.py) · [子任务](agent/subagent.py) · [LangGraph](agent/langgraph/) |
| 资料与工具 | [工具注册](tools/__init__.py) · [Skills 与 MCP](tools/research.py) · [本地检索](rag/index.py) |
| 质量与成本 | [调用日志](agent/telemetry.py) · [固定题集与离线评分](eval/README.md) · [指标定义](eval/metrics.md) |

```powershell
# 不需要模型密钥的工作台和集成测试
python -m unittest tests.test_workspace_web tests.test_experiments tests.test_research_extensions tests.test_zotero_local tests.test_feishu_docs -v

# 检查本地文档检索
python -m rag.index build
python -m rag.index search "实验记录 飞书" --top-k 3
```

## 学习路线

想了解项目如何从一个工具循环发展为个人科研助手，可以按顺序阅读，也可以直接跳到相关模块。

| 基础能力 | 研究流程与工作台 |
| --- | --- |
| [Step 1 · 最小 ReAct 循环](docs/step1.md) | [Step 6 · 会话上下文压缩](docs/step6.md) |
| [Step 2 · 多工具与统一接口](docs/step2.md) | [Step 7 · 研究质量与预算](docs/step7.md) |
| [Step 3 · 任务拆分与子 Agent](docs/step3.md) | [Step 8 · 检查点与中断恢复](docs/step8.md) |
| [Step 4 · Hooks 与上下文管理](docs/step4.md) | [Step 9 · 本地文档 RAG](docs/step9.md) |
| [Step 5 · LangGraph 研究编排](docs/step5.md) | [Step 10 · 个人科研助手与实验工作台](docs/step10.md) |

最新进展见 [Step 11 · arXiv 论文日报与 MCP 目录整理](docs/step11.md)，后续计划见 [TODO](TODO.md)。

更多设计背景见 [架构说明](docs/architecture.md) 和 [Harness 设计](docs/harness.md)。
