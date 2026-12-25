"""只读个人文献索引。只搜索同目录 papers.json，不接收文件路径。"""
import json
from pathlib import Path

from mcp.server.mcpserver import MCPServer

server = MCPServer("library")


@server.tool()
def search_papers(query: str) -> str:
    """按标题、作者、标签或标识符搜索个人文献条目，最多返回十条。"""
    papers = json.loads(Path(__file__).with_name("papers.json").read_text(encoding="utf-8-sig"))
    return json.dumps([p for p in papers if query.casefold() in
                       json.dumps(p, ensure_ascii=False).casefold()][:10], ensure_ascii=False)


if __name__ == "__main__":
    server.run(transport="stdio")
