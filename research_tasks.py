"""Local dashboard for LangGraph threads. The saver is the source of truth."""
import json
import os
from contextlib import contextmanager
from pathlib import Path
from threading import Event, Lock, Thread
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from tools.research import DEEP_RESEARCH, catalog
from agent.langgraph.checkpoint import memory_checkpointer, open_checkpointer
from agent.langgraph.lg_builder import create_graph
from agent.langgraph.main import _save_report

router = APIRouter()
memory = memory_checkpointer()
guard = Lock()
active = {}
errors = {}
nodes = ["plan", "research", "critic", "revise", "write", "validate"]


@router.get("/tasks")
def page():
    return FileResponse(Path(__file__).parent / "web/tasks.html")


@contextmanager
def storage(owner=None):
    if os.getenv("RESEARCH_CHECKPOINT_BACKEND", "postgres").lower() == "memory":
        yield memory
        return
    with open_checkpointer(thread_lock=owner) as saver:
        yield saver


def thread_ids(saver):
    if saver is memory:
        return dict.fromkeys(list(saver.storage), False)
    rows = saver.conn.execute(
        # Observe session locks without taking locks that could block a simultaneous resume.
        """SELECT thread_id, EXISTS (
            SELECT 1 FROM pg_locks WHERE locktype = 'advisory' AND granted AND objsubid = 1
            AND database = (SELECT oid FROM pg_database WHERE datname = current_database())
            AND classid::bigint = ((lock_key >> 32) & 4294967295)
            AND objid::bigint = (lock_key & 4294967295)
        ) AS busy FROM (
            SELECT DISTINCT thread_id, hashtextextended(thread_id, 0) AS lock_key
            FROM checkpoints WHERE checkpoint_ns = ''
        ) AS threads"""
    )
    return {row["thread_id"]: row["busy"] for row in rows}


def summary(snap):
    v = snap.values
    completed = []
    for key in v.get("completed_queries", []):
        try:
            parts = json.loads(key)
        except (ValueError, TypeError):
            parts = None
        completed.append(parts[1] if isinstance(parts, list) and len(parts) == 2 else key)
    pending = [item["query"] for item in v.get("frontier", []) if item.get("query")]
    return dict(completed=completed, pending=pending, topic=v.get("topic"), run=v.get("run_id"), time=snap.created_at,
                next=list(snap.next), status=v.get("status"),
                done=len(v.get("completed_queries", [])), todo=len(v.get("frontier", [])))


def snapshot(graph, key):
    return graph.graph.get_state({"configurable": {"thread_id": key}})


@contextmanager
def reader():
    try:
        with storage() as saver:
            yield create_graph(checkpointer=saver, verbose=False), saver
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(503, "检查点读取失败，请检查 PostgreSQL 服务和数据库配置。") from exc


@router.get("/api/research")
def index():
    rows = {}
    with reader() as (graph, saver):
        for key, locked in thread_ids(saver).items():
            snap = snapshot(graph, key)
            if snap.values.get("topic"):
                rows[key] = dict(summary(snap), external=locked)
        persistent = saver is not memory
    with guard:
        for key, (topic, _) in active.items():
            rows.setdefault(key, {"topic": topic})
        for key, (topic, message) in errors.items():
            rows.setdefault(key, {"topic": topic})["error"] = message
        for key, row in rows.items():
            row.update(id=key, running=key in active or row.get("external", False),
                       external=key not in active and row.get("external", False),
                       pausing=key in active and active[key][1].is_set())
    return dict(persistent=persistent, tasks=sorted(
        rows.values(), key=lambda r: (r["running"], r.get("time") or ""), reverse=True))


@router.get("/api/research/history")
def history(key: str, before: str | None = None):
    config = {"configurable": {"thread_id": key}}
    cursor = {"configurable": {"thread_id": key, "checkpoint_id": before}} if before else None
    with reader() as (graph, _):
        latest = snapshot(graph, key)
        if not latest.values:
            raise HTTPException(404, "尚无检查点")
        items = list(graph.graph.get_state_history(config, before=cursor, limit=31))
        return dict(report=latest.values.get("report"), items=[
            summary(s) for s in items[:30] if s.values.get("topic")
        ], before=items[29].config["configurable"]["checkpoint_id"] if len(items)>30 else None)


def execute(key, topic, pause, resume=False, *, instructions="", max_depth=None, progress=None):
    with storage(key) as saver:
        graph = create_graph(checkpointer=saver, interrupt_after=nodes, verbose=False)
        if progress:
            progress("规划研究问题")
        if resume:
            state = graph.resume(key)
        else:
            state = graph.run(topic, thread_id=key, user_instructions=instructions, max_depth=max_depth)
        labels = {"research":"检索研究证据", "critic":"评估证据", "revise":"补充研究计划",
                  "write":"撰写报告", "validate":"校验引用"}
        while pending := graph.get_state(key)[1]:
            if pause.is_set():
                return None
            if progress:
                progress(f"{labels.get(pending[0], pending[0])} · 已执行 {state.depth} 次查询")
            state = graph.resume(key)
        _save_report(state.topic, state)
        return state


def run_workspace(topic, *, instructions, max_depth, progress=None):
    key, pause = uuid4().hex, Event()
    with guard:
        active[key] = (topic, pause)
    try:
        return execute(key, topic, pause, instructions=instructions, max_depth=max_depth, progress=progress)
    except (Exception, SystemExit) as exc:
        with guard:
            errors[key] = (topic, f"研究失败（{type(exc).__name__}），请检查研究任务详情。")
        raise
    finally:
        with guard:
            active.pop(key, None)


def work(key, topic, pause, resume, instructions):
    try:
        execute(key, topic, pause, resume, instructions=instructions)
    except (Exception, SystemExit) as exc:
        with guard:
            errors[key] = (topic, f"执行失败（{type(exc).__name__}），请检查模型、数据库或线程占用情况。")
    finally:
        with guard:
            active.pop(key, None)


def launch(key, topic, resume=False):
    if not os.getenv("LLM_API_KEY"):
        raise HTTPException(503, "请配置 LLM_API_KEY 并重启服务。")
    entry = catalog().get(DEEP_RESEARCH)
    if not resume and (not entry or entry.executor != "langgraph"):
        raise HTTPException(503, "深度研究技能不可用")
    instructions = entry.instructions if not resume else ""
    with guard:
        if key in active:
            raise HTTPException(409, "该任务正在执行")
        pause = Event()
        active[key] = (topic, pause)
        errors.pop(key, None)
    Thread(target=work, args=(key, topic, pause, resume, instructions), daemon=True).start()
    return {"id": key}


class Topic(BaseModel):
    topic: str = Field(min_length=1, max_length=8000)


@router.post("/api/research", status_code=202)
def start(data: Topic):
    if not data.topic.strip():
        raise HTTPException(422, "请输入研究问题")
    with reader():
        pass
    return launch(uuid4().hex, data.topic.strip())


@router.post("/api/research/resume", status_code=202)
def resume(key: str):
    with reader() as (graph, _):
        snap = snapshot(graph, key)
        if not snap.values or not snap.next:
            raise HTTPException(409, "没有可继续的检查点")
        return launch(key, snap.values["topic"], True)


@router.post("/api/research/pause")
def pause(key: str):
    with guard:
        if key not in active:
            raise HTTPException(409, "只能暂停本服务正在执行的研究")
        active[key][1].set()
    return {"id": key}
