"""Feishu Docs MCP. The UI starts an isolated writer only for confirmed exports."""
import os
import re
import sys
import uuid

import httpx
from mcp.server.mcpserver import MCPServer

if __name__ == "__main__":
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from experiments import Experiment, database

server = MCPServer("feishu")
ROOT = "https://open.feishu.cn/open-apis"
ENV = ("FEISHU_APP_ID", "FEISHU_APP_SECRET", "FEISHU_FOLDER_TOKEN")


def configured():
    return all(os.getenv(k, "").strip() for k in ENV)


def link(db, key):
    return db.execute("SELECT document, published FROM feishu_links WHERE experiment=%s", (key,)).fetchone()


def request(path, token="", body=None, params=None):
    headers = {"Authorization": "Bearer " + token} if token else {}
    try:
        r = httpx.request("GET" if body is None else "POST", ROOT+path, headers=headers,
                          json=body, params=params, timeout=8, trust_env=False)
        payload = r.json()
    except (httpx.HTTPError, ValueError):
        raise ValueError("飞书连接异常，请检查网络，重试前请先核对云端记录。") from None
    if not r.is_success or payload.get("code") != 0:
        raise ValueError(f"飞书请求失败（{payload.get('code', r.status_code)}），请检查应用权限和目录授权。")
    return payload


def auth():
    if not configured():
        raise ValueError("请配置飞书应用和目标文件夹后重启服务。")
    return request("/auth/v3/tenant_access_token/internal", body={
        "app_id": os.environ["FEISHU_APP_ID"], "app_secret": os.environ["FEISHU_APP_SECRET"]
    })["tenant_access_token"]


def blocks(item, version):
    result = []

    def add(kind, value):
        num = {"heading2": 4, "heading3": 5, "bullet": 12, "text": 2}[kind]
        for pos in range(0, len(value), 1000):
            result.append({"block_type": num, kind: {"elements": [
                {"text_run": {"content": value[pos:pos+1000]}}]}})

    add("heading2", f"{item.title} · v{version}")
    add("text", f"{item.project} · {item.day} · {item.status}")
    for heading, text in [("实验设置", item.setup), ("参数", item.parameters),
                          ("结果指标", item.metrics), ("实验正文", item.document),
                          ("结论与后续计划", item.notes)]:
        if not text:
            continue
        add("heading3", heading)
        code = False
        for line in text.splitlines():
            if line.startswith("```"):
                code = not code
            match = None if code else re.match(r"^(#{1,6}|[-*]) (.+)", line)
            if match:
                add("heading3" if line.startswith("#") else "bullet", match[2])
            else:
                add("text", line or " ")
    if len(result) > 1000:
        raise ValueError("正文过长，请拆分成多篇记录。")
    return result


def publish(experiment_id: int, version: int) -> str:
    """将已确认的本地实验版本追加至专属飞书文档。"""
    with database() as db:
        row = db.execute("SELECT body FROM experiments WHERE id=%s AND version=%s FOR UPDATE",
                         (experiment_id, version)).fetchone()
        if not row:
            raise ValueError("实验记录已变更，请刷新。")
        item = Experiment.model_validate_json(row[0])
        children = blocks(item, version)
        saved = link(db, experiment_id)
        if saved and saved[1] >= version:
            return saved[0]
        token = auth()
        if saved:
            doc = saved[0]
        else:
            doc = request("/docx/v1/documents", token, {
                "title": f"{item.project} · {item.title}"[:150],
                "folder_token": os.environ["FEISHU_FOLDER_TOKEN"],
            })["data"]["document"]["document_id"]
            if not re.fullmatch(r"[a-zA-Z0-9_-]+", doc):
                raise ValueError("飞书未返回有效文档标识。")
            db.execute("INSERT INTO feishu_links VALUES(%s,%s,0)", (experiment_id, doc))
            db.commit()
            if not db.execute("SELECT 1 FROM experiments WHERE id=%s AND version=%s FOR UPDATE",
                              (experiment_id, version)).fetchone() or link(db, experiment_id)[1] >= version:
                raise ValueError("Experiment version changed")
        for offset in range(0, len(children), 50):
            operation = str(uuid.uuid5(uuid.NAMESPACE_URL, f"{doc}/{version}/{offset}"))
            request(f"/docx/v1/documents/{doc}/blocks/{doc}/children", token,
                    {"children": children[offset:offset+50], "index": -1},
                    {"client_token": operation, "document_revision_id": -1})
        db.execute("UPDATE feishu_links SET published=%s WHERE experiment=%s", (version, experiment_id))
        return doc


@server.tool()
def read_experiment(experiment_id: int) -> str:
    """用本地实验编号读取已关联飞书文档的纯文本。仅在用户明确指定时使用。"""
    with database() as db:
        saved = link(db, experiment_id)
    if not saved:
        raise ValueError("本地实验尚未关联飞书文档。")
    content = request(f"/docx/v1/documents/{saved[0]}/raw_content", auth())["data"]["content"]
    return content[-6000:]


if __name__ == "__main__":
    if "--writer" in sys.argv:
        server.tool()(publish)
    server.run(transport="stdio")
