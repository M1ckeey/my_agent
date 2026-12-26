from pathlib import Path
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from psycopg.errors import UniqueViolation

import chat_store
from agent import memory

router = APIRouter()


class Entry(BaseModel):
    title: str = Field(default="",max_length=40)
    summary: str = Field(default="",max_length=80)
    content: str = Field(min_length=1,max_length=400)
    kind: Literal["core","note"]
    status: Literal["active","archived","pending"] = "active"
    version: int = 0


@router.get("/memory")
def memory_page():
    return FileResponse(Path(__file__).parent/"web/memory.html")


def listing(db):
    rows = db.execute("""SELECT * FROM loom_memories ORDER BY updated_at DESC""").fetchall()
    return dict(entries=rows,limit=memory.CORE_LIMIT)


@router.get("/api/memory")
def index():
    with chat_store.connect() as db:
        memory.ensure(db)
        return listing(db)


def write(data, key=None):
    content = data.content.strip()
    if not content or "\x00" in content or any(memory.SECRET.search(v) or "\x00" in v for v in (content,data.title,data.summary)):
        raise HTTPException(422,"请输入有效内容，请勿记录密码、密钥或访问令牌。")
    try:
        with chat_store.connect() as db:
            memory.ensure(db)
            with db.transaction():
                db.execute("SELECT pg_advisory_xact_lock(%s)",(memory.LOCK,))
                if key:
                    changed = db.execute("""UPDATE loom_memories SET title=%s,summary=%s,content=%s,kind=%s,
                        status=%s,version=version+1,updated_at=now() WHERE id=%s AND version=%s""",
                        (data.title,data.summary,content,data.kind,data.status,key,data.version))
                    if not changed.rowcount:
                        raise HTTPException(409,"记忆已更新或删除，请刷新页面。")
                else:
                    db.execute("""INSERT INTO loom_memories(id,title,summary,content,kind,status)
                        VALUES(%s,%s,%s,%s,%s,%s)""",(uuid4(),data.title,data.summary,content,data.kind,data.status))
                count = db.execute("""SELECT coalesce(sum(length(content)),0) AS n
                    FROM loom_memories WHERE kind='core' AND status='active'""").fetchone()["n"]
                if count>memory.CORE_LIMIT:
                    raise HTTPException(422,"核心记忆超过容量，请精简或改为按需召回。")
            return listing(db)
    except UniqueViolation:
        raise HTTPException(409,"这条记忆已存在，请检查已归档或待确认列表。") from None


@router.post("/api/memory")
def create(data: Entry):
    return write(data)


@router.put("/api/memory/{key}")
def update(key: UUID, data: Entry):
    return write(data,key)


@router.delete("/api/memory/{key}")
def remove(key: UUID, version: int):
    with chat_store.connect() as db:
        memory.ensure(db)
        if not db.execute("DELETE FROM loom_memories WHERE id=%s AND version=%s",
                          (key,version)).rowcount:
            raise HTTPException(409,"记忆已更新或删除，请刷新页面。")
        return listing(db)
