# 科研助手 MCP

此目录存放本地 MCP 客户端、服务、配置和示例。请勿创建 mcp/__init__.py，以免遮蔽已安装的 Python MCP SDK。应用通过 tools.mcp_local 导入本目录的模块。

| 文件 | 用途 |
| --- | --- |
| [client.py](client.py) | 读取配置、校验工具白名单，按请求启动 stdio 服务 |
| [mcp.zotero.json](mcp.zotero.json) · [zotero_mcp.py](zotero_mcp.py) | 只读搜索个人文库和读取摘要 |
| [feishu_mcp.py](feishu_mcp.py) | 读取关联文档，工作台单独启动确认后的发布工具 |
| [mcp.example.json](mcp.example.json) · [示例](examples/library_server.py) | 本机样例文库，不需要密钥 |

在根目录 .env 设置 MY_AGENT_MCP_CONFIG=mcp/mcp.zotero.json 或 mcp/mcp.example.json，重启工作台。相对路径和服务参数从项目根目录解析。原先两个根目录配置文件名继续兼容。凭据留在本地环境中，不要写入 JSON。详见 [接入说明](../docs/research-assistant.md) 和 [飞书授权](../docs/feishu.md)。
