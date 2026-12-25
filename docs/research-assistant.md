# 个人科研助手

在仓库根目录使用 Python 3.11+，沿用原有模型配置。先运行离线自检，再使用模型。

```powershell
python -m pip install -r requirements.txt
python -m unittest tests.test_research_extensions
$env:MY_AGENT_MCP_CONFIG = (Resolve-Path .\mcp/mcp.example.json).Path
python main.py "先查个人文库中的 Transformer，列出匹配论文的标题和链接。不要联网。"
python main.py "加载 literature-review，检索视觉语言导航中长期记忆的论文，区分摘要和全文证据"
```

## 工作流程

主助手和研究子任务可以按需调用 load_skill。把可信的 Markdown 放到 skills/目录名/SKILL.md，参考 paper-reading。目录名只用小写英文、数字和短横线，YAML 中 name 与目录名一致，description 描述适用任务。单文件上限 32 KiB。启动新任务时刷新目录。只读取文字，不自动执行脚本。

## 连接文献库

示例服务用只读方式检索 mcp/examples/papers.json 中的一条样本。可以替换为自己的 JSON 数组。不要提交私有数据。未设置 MY_AGENT_MCP_CONFIG 时不启动任何服务。可在本机 .env 中设置该变量为配置文件绝对路径。

research_mcp 空参列服务，传 server 列工具和输入 schema，再传 server、tool、arguments 执行。每次调用建立一个独立的 stdio 会话，超时 30 秒。只支持无状态工具，暂不支持远程 HTTP、资源或提示词协议。科研子任务只可使用显式配置的工具，请仅启用只读查询。

参照 mcp/mcp.example.json 添加服务。command 为本机程序，python 表示当前解释器，args 相对项目根目录，allow 必须逐项列出工具名。需要凭证时用 pass_env 数组列出环境变量名，不写密钥。只加载自己审核过的配置和程序，子进程拥有当前用户权限。工具结果会发给模型，敏感数据不要接入。检索结果需核查原始论文，工具输出不会自动成为已验证的引用。

## Zotero 个人文库

打开 Zotero 的设置 → 高级，启用本地 API。在 .env 设置 MY_AGENT_MCP_CONFIG=mcp/mcp.zotero.json 并重启工作台。侧栏 MCP 服务可检查连接。此配置替代示例文库。只读个人库题录、摘要和标签，不读取 PDF、笔记或修改条目。检索时工具结果会进入模型上下文。删除该配置行并重启可停用。
