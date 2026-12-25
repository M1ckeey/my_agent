"""Read-only MCP tools for Zotero's local personal library."""
import json
import re

import httpx
from mcp.server.mcpserver import MCPServer

server = MCPServer("zotero")


def get(path, **params):
    try:
        response = httpx.get("http://127.0.0.1:23119/api/users/0/" + path,
                             params=params, timeout=8, trust_env=False,
                             headers={"Zotero-API-Version": "3"})
    except httpx.HTTPError as exc:
        raise ValueError("无法连接本机 Zotero，请先打开桌面客户端。") from exc
    if response.status_code == 403:
        raise ValueError("Zotero 本地 API 未启用，请在设置 → 高级中允许本机应用与 Zotero 通信。")
    if response.status_code != 200:
        raise ValueError(f"Zotero 返回 HTTP {response.status_code}")
    return response.json()


def paper(row, detail=False):
    data = row["data"]
    authors = [c.get("name") or " ".join((c.get("firstName",""),c.get("lastName",""))).strip()
               for c in data.get("creators", []) if c.get("creatorType") in ("author","editor")]
    result = dict(key=row["key"], title=data.get("title","")[:320], authors=authors[:6],
                  date=data.get("date",""), doi=data.get("DOI",""),
                  url=data.get("url","")[:400], journal=data.get("publicationTitle","")[:180])
    if detail:
        result.update(abstract=data.get("abstractNote","")[:4500],
                      tags=[t["tag"] for t in data.get("tags",[])][:25])
    return result


@server.tool()
def search_papers(query: str, limit: int = 5) -> str:
    """按题名、作者或年份搜索 Zotero 个人文库，返回最多 10 条题录和 key。"""
    if not query.strip() or len(query)>300:
        raise ValueError("请输入 1 至 300 字的检索词")
    rows = get("items/top", q=query.strip(), qmode="titleCreatorYear",
               limit=min(10,max(1,limit)), itemType="-attachment || note")
    return json.dumps([paper(row) for row in rows], ensure_ascii=False)


@server.tool()
def get_paper(key: str) -> str:
    """使用搜索结果中的 Zotero 条目 key 获取题录、摘要和标签，不含 PDF 全文。"""
    if not re.fullmatch("[A-Z0-9]{8}", key):
        raise ValueError("无效的 Zotero key")
    return json.dumps(paper(get("items/"+key), True), ensure_ascii=False)


if __name__ == "__main__":
    server.run(transport="stdio")
