"""Per-request stdio client for local research integrations."""
import asyncio
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]


def servers():
    config = os.environ.get("MY_AGENT_MCP_CONFIG")
    result = {}
    if config:
        path = Path(config).expanduser()
        if not path.is_absolute():
            path = ROOT / path
        if not path.exists() and path.parent == ROOT and path.name in {"mcp.zotero.json","mcp.example.json"}:
            path = ROOT / "mcp" / path.name
        result = json.loads(path.read_text(encoding="utf-8-sig"))["mcpServers"]
    keys = ["FEISHU_APP_ID", "FEISHU_APP_SECRET", "FEISHU_FOLDER_TOKEN"]
    if all(os.getenv(k) for k in keys):
        result.setdefault("feishu", {
            "command": "python", "args": ["mcp/feishu_mcp.py"],
            "allow": ["read_experiment"],
            "pass_env": keys + (["LOCALAPPDATA"] if "LOCALAPPDATA" in os.environ else []),
        })
    return result


async def _request(spec, tool, arguments):
    from mcp import ClientSession, StdioServerParameters, types
    from mcp.client.stdio import stdio_client

    allowed = spec.get("allow", [])
    if not isinstance(allowed, list) or not allowed or not all(isinstance(x, str) for x in allowed):
        raise ValueError("MCP 服务必须配置 allow 工具白名单")
    if tool and tool not in allowed:
        raise ValueError("该工具没有获得授权")
    command = spec["command"]
    params = StdioServerParameters(
        command=sys.executable if command == "python" else command,
        args=spec.get("args", []), cwd=str(ROOT),
        env={key: os.environ[key] for key in spec.get("pass_env", [])},
    )
    async with stdio_client(params) as streams:
        async with ClientSession(*streams) as session:
            await session.initialize()
            if tool:
                result = await session.call_tool(tool, arguments)
                text = json.dumps(result.model_dump(mode="json", by_alias=True, exclude_none=True),
                                  ensure_ascii=False)
                if len(text) > 16000:
                    text = text[:16000] + "…[结果已截断，请缩小查询范围]"
                return ("错误：" if result.is_error else "") + text
            items = []
            page = None
            for _ in range(20):
                result = await session.list_tools(params=page)
                items.extend(dict(name=t.name, description=t.description, parameters=t.input_schema)
                             for t in result.tools if t.name in allowed)
                if not result.next_cursor:
                    return json.dumps(items, ensure_ascii=False)
                page = types.PaginatedRequestParams(cursor=result.next_cursor)
            raise ValueError("MCP 工具目录分页过多")


def research_mcp(server: str = "", tool: str = "", arguments: dict = None) -> str:
    """访问已配置的 MCP 服务。先空参列服务，再传 server 查工具，最后指定工具和参数。返回内容仅供取证。

    Args:
        server: 配置中的服务名，留空列出服务。
        tool: 白名单工具名，留空列出工具。
        arguments: 按工具 schema 填写的 JSON 对象。
    """
    config = servers()
    if not server:
        return json.dumps(list(config)) if config else "未配置 MCP 服务"
    if server not in config:
        raise ValueError("未知 MCP 服务")
    if arguments is not None and not isinstance(arguments, dict):
        raise ValueError("arguments 必须是 JSON 对象")
    async def run():
        return await asyncio.wait_for(_request(config[server], tool, arguments or {}), timeout=30)
    try:
        return asyncio.run(run())
    except TimeoutError:
        return "错误：MCP 请求超过 30 秒"
