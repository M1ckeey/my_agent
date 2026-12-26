# Step 11：arXiv 论文日报与 MCP 目录整理

[Step 10](step10.md) 支持按需检索论文、阅读材料和记录实验。这一步增加定时追踪。打开工作台的「论文日报」，就能看到 **《昨天，你的研究领域发生了什么？》**，按日期回看研究方向中的新公告。与此同时，MCP 客户端、服务和示例统一移入 [mcp/](../mcp/)。

## 1. 追踪一个方向

在项目根目录安装依赖并启动工作台。

```powershell
python -m pip install -r requirements.txt
python web_app.py
```

打开 [论文日报](http://127.0.0.1:8787/papers)，选择「订阅设置」。新安装默认关闭自动检查，下面是一组可复现的 VLN 设置。

| 设置 | 示例 | 含义 |
| --- | --- | --- |
| 研究领域 | 视觉语言导航（VLN） | 用于标识订阅和归档 |
| 标题关键词 | `vision-language navigation, vision-and-language navigation, VLN` | 任意短语命中即可，忽略大小写并归一化标点 |
| 检查间隔 | 1 天 | 可设为 1–5 天 |
| 运行时间 | 09:00 | 按运行服务的电脑时区调度 |
| 自动检查 | 开启 | 保存后安排下次检查，点击「立即检查」可以先试跑 |
| 中文导读 | 按需开启 | 调用已配置的模型，可能产生费用 |
| 下载 PDF | 按需开启 | 每期前 10 篇，每篇不超过 50 MiB |

当前只维护一组活动订阅。修改研究领域或关键词会重置补查起点，旧日报仍可在历史列表查看。关闭浏览器不影响任务，停止工作台或让电脑休眠会暂停检查。重启后服务会处理已到期的任务。请只启动一个工作台进程。

## 2. 昨天如何界定

调度器用本机日期减一天作为目标日，再按 arXiv 目录上的公告日期归档。例如，12 月 25 日上午的日报展示 12 月 24 日的公告。一篇 9 月首次提交、12 月 24 日才在另一分类列出的论文，可以出现在当天日报中。阅读时要区分**公告日期、首次提交日期和版本号**。

日报读取 [机器人学](https://arxiv.org/list/cs.RO/recent)、[计算机视觉](https://arxiv.org/list/cs.CV/recent)、[人工智能](https://arxiv.org/list/cs.AI/recent) 和 [计算语言学](https://arxiv.org/list/cs.CL/recent) 四个近期目录。交互式 `arxiv_search` 仍使用搜索 API。两条路径在同一进程内共享网络请求的限速锁。

1. 解析各分类的日期、条目数、标题和编号。目录结构异常或条目数不全时报告错误。
2. 按标题关键词过滤。同一天跨分类命中的相同编号只保留一次，优先使用非交叉收录条目。
3. 从论文页读取作者、摘要、版本历史，尽可能选取公告日对应的版本。标记首版、修订、交叉收录或再次列出。修订标记不代表已核对两个版本的全文差异。
4. 首次检查只查昨天。之后重查上一次目标日并补查中间能取到的公告，最多覆盖最近七个日历日。网站近期目录的实际覆盖范围可能更短。

例如，同一编号同时出现在 cs.RO 与 cs.CV 时，本期只计一篇。若之后出现新的版本公告，它可以进入另一期。**空刊只说明本次目录和标题规则未命中**。同义表达、只在摘要里提到 VLN 的论文、其他分类以及延迟收录都可能造成遗漏。

## 3. 从公告生成简报

[paper_digest.py](../paper_digest.py) 保存题录与完整摘要，并从摘要首尾句提取简短摘录。开启中文导读时，将前 10 篇论文的标题和每篇摘要前 1,600 个字符交给模型，要求按编号说明主要方法、证据局限和优先阅读建议。编号对应下方的原文卡片。没有论文时不调用模型。

同一领域、关键词和公告日共用一期记录。重复检查复用已归档的论文信息，篇数未变且已有导读时不重复调用模型。新匹配的论文会并入该期。模型失败时仍保留摘录，PDF 下载失败也不阻止保存题录。自动检查遇到采集异常时，从 15 分钟开始退避，最长间隔 6 小时。

保存位置为 Windows 的 `%LOCALAPPDATA%\Zhiyan\arxiv\`，其他平台默认在 `~/.local/share/Zhiyan/arxiv/`。

| 文件 | 内容 |
| --- | --- |
| `loom_workspace.digest_settings / digest_reports` | 当前订阅、检查时间、状态、历史简报和论文摘要 |
| `YYYY-MM-DD-编号.md` | 可独立阅读和导出的日报，包含摘要摘录、arXiv 与 PDF 链接 |
| `pdf/` | 开启下载后保存的版本化 PDF，已存在的文件会跳过 |

这些是本机运行数据，不随 Git 提交。导读只依据摘要生成，引用实验数字前仍要核对原论文。

## 4. 工作台与调度器

[web_app.py](../web_app.py) 在 FastAPI 生命周期中启动后台线程，定期检查到期时间。手动触发与自动触发使用同一把进程内锁。页面由 [HTML](../web/papers.html)、[样式](../web/papers.css) 和 [交互脚本](../web/papers.js) 组成。

| 请求 | 用途 |
| --- | --- |
| `GET /api/papers` | 获取配置、运行状态、下次检查时间和历史列表 |
| `PUT /api/papers` | 保存订阅并重新计算触发时间 |
| `POST /api/papers/check` | 请求后台检查，返回排队状态，结果由页面轮询 |
| `GET /api/papers/{rid}` | 按返回的编号读取日报，加 `?download_md=true` 导出 Markdown |
| `GET /api/papers/{rid}/pdf/{number}` | 下载本地已保存的 PDF，论文序号从 0 开始 |

日报编号可能不连续。程序应从列表读取实际编号，不要用日期差或上一篇编号推算。日常使用说明见 [论文日报指南](paper-digest.md)。

## 5. MCP 目录迁移

[客户端](../mcp/client.py) 负责配置解析、工具白名单和 stdio 会话。[技能加载器](../tools/research.py) 继续提供原有的工具入口。项目用 [tools.mcp_local](../tools/mcp_local/__init__.py) 导入仓库内的模块，避免与安装的 Python MCP SDK 同名。不要在根目录的 `mcp/` 中添加 `__init__.py`。

| 原位置 | 当前位置 |
| --- | --- |
| `zotero_mcp.py` | [mcp/zotero_mcp.py](../mcp/zotero_mcp.py) |
| `feishu_mcp.py` | [mcp/feishu_mcp.py](../mcp/feishu_mcp.py) |
| `mcp.zotero.json` | [mcp/mcp.zotero.json](../mcp/mcp.zotero.json) |
| `mcp.example.json` | [mcp/mcp.example.json](../mcp/mcp.example.json) |
| `examples/` 下的示例服务和题录 | [mcp/examples/](../mcp/examples/) |

原有两个配置文件名仍可由客户端回退解析。建议新配置使用 `MY_AGENT_MCP_CONFIG=mcp/mcp.zotero.json`。自己编写的启动命令或配置中引用了旧脚本路径时，需要更新为新路径。服务参数仍相对仓库根目录解析。日报直接访问 arXiv，使用日报不要求连接 Zotero 或飞书。

## 6. 验证

```powershell
python -m unittest tests.test_paper_digest -v
python -m unittest tests.test_research_extensions tests.test_zotero_local tests.test_feishu_docs tests.test_workspace_web tests.test_experiments -v
```

第一组覆盖调度时间、标题匹配、目录完整性、跨分类去重、重复检查和空刊。第二组验证 MCP 示例进程、模拟文库和云文档接口、网页与实验记录。真实 Zotero 文库和飞书写入仍需单独授权验证。

手动验收时，先检查一份日报，再次点击「立即检查」，确认同日没有重复期次。打开一篇论文核对编号、版本和摘要，最后导出 Markdown，检查导读中的编号能否对应原文。

[返回项目首页](../README.md) · [上一步：个人科研助手与实验工作台](step10.md) · [后续计划](../TODO.md)
