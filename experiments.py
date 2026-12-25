"""Local notebook. Store separate from the repository and the agent's file tools."""
import os
from project_schema import migrate, resolve_project
import sqlite3
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

router = APIRouter(prefix="/api/experiments")
DB = Path(os.getenv("LOCALAPPDATA") or Path.home() / ".local/share") / "Zhiyan" / "experiments.sqlite3"


class Experiment(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    title: str = Field(min_length=1, max_length=160)
    project: str = Field(min_length=1, max_length=100)
    day: date
    status: Literal["计划中", "进行中", "已完成", "失败"]
    document: str = Field(default="", max_length=64000)
    setup: str = Field(default="", max_length=4000)
    parameters: str = Field(default="", max_length=8000)
    metrics: str = Field(default="", max_length=8000)
    notes: str = Field(default="", max_length=16000)


@contextmanager
def database():
    DB.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB)
    try:
        with con:
            con.execute("""CREATE TABLE IF NOT EXISTS experiments(
                id INTEGER PRIMARY KEY AUTOINCREMENT, version INTEGER NOT NULL DEFAULT 1,
                body TEXT NOT NULL)""")
            con.execute("""CREATE TABLE IF NOT EXISTS feishu_links(
                experiment INTEGER PRIMARY KEY, document TEXT NOT NULL, published INTEGER NOT NULL)""")
            migrate(con)
            yield con
    finally:
        con.close()


@router.get("")
def experiments(project_id: int | None = None):
    with database() as db:
        rows = db.execute("SELECT id, version, body, project_id FROM experiments WHERE (? IS NULL OR project_id=?) ORDER BY id DESC", (project_id,project_id))
        return [dict(id=i, version=v, project_id=pid, **Experiment.model_validate_json(body).model_dump())
                for i, v, body, pid in rows]


@router.post("", status_code=201)
def create(item: Experiment):
    with database() as db:
        pid = resolve_project(db,item.project)
        cur = db.execute("INSERT INTO experiments(body,project_id) VALUES (?,?)", (item.model_dump_json(),pid))
        return {"id": cur.lastrowid, "version": 1, "project_id":pid}


def check(cur):
    if cur.rowcount != 1:
        raise HTTPException(409, "记录已被修改或删除，请刷新后再试。")


@router.put("/{key}")
def update(key: int, item: Experiment, version: int = Query(ge=1)):
    with database() as db:
        pid = resolve_project(db,item.project)
        if db.execute("SELECT 1 FROM hypothesis_experiments WHERE experiment_id=? AND project_id<>?",(key,pid)).fetchone():
            raise HTTPException(409,"该实验已关联假设，请先解除关联再移动")
        check(db.execute("UPDATE experiments SET body=?,project_id=?,version=version+1 WHERE id=? AND version=?",
                         (item.model_dump_json(), pid, key, version)))
        return {"id": key, "version": version + 1,"project_id":pid}


@router.delete("/{key}")
def remove(key: int, version: int = Query(ge=1)):
    with database() as db:
        check(db.execute("DELETE FROM experiments WHERE id=? AND version=?", (key, version)))
        db.execute("DELETE FROM feishu_links WHERE experiment=?", (key,))
        return {"deleted": key}

@router.post("/preview")
def preview(item: Experiment):
    from markdown_it import MarkdownIt
    md = MarkdownIt("commonmark", {"html": False}).enable("table").disable("image")
    return {"html": md.render(item.document)}


@router.get("/{key}/feishu")
def status(key: int):
    with database() as db:
        row = db.execute("SELECT document,published FROM feishu_links WHERE experiment=?", (key,)).fetchone()
        return {"configured": all(os.getenv(k,"").strip() for k in
                ("FEISHU_APP_ID","FEISHU_APP_SECRET","FEISHU_FOLDER_TOKEN")),
                "document": row[0] if row else None, "published": row[1] if row else 0}


@router.post("/{key}/feishu")
async def export(key: int, version: int = Query(ge=1)):
    import asyncio
    import json
    from tools.research import _request

    if not status(key)["configured"]:
        raise HTTPException(409, "尚未配置飞书应用。")
    spec = {"command":"python", "args":["mcp/feishu_mcp.py","--writer"], "allow":["publish"],
            "pass_env":[k for k in ("LOCALAPPDATA","FEISHU_APP_ID","FEISHU_APP_SECRET",
                                     "FEISHU_FOLDER_TOKEN") if k in os.environ]}
    try:
        text = await asyncio.wait_for(_request(spec, "publish", {"experiment_id":key,"version":version}), 60)
    except Exception:
        raise HTTPException(502,"飞书 MCP 连接失败或超时，请先检查云端是否已写入。") from None
    if text.startswith("错误："):
        message = json.loads(text[3:])["content"][0]["text"]
        raise HTTPException(502, message[:250])
    return status(key)
