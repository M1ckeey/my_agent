"""Local research workspace. Run with python web_app.py."""
import os
from pathlib import Path
from threading import Lock, Thread
from time import monotonic
from uuid import UUID, uuid4

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from markdown_it import MarkdownIt
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from agent.loop import run_agent
import chat_store
import memory_api
from agent import memory
import paper_digest
import projects
import research_tasks
from experiments import router as experiment_router
from tools.research import catalog, servers

WEB = Path(__file__).parent / "web"
app = FastAPI(lifespan=paper_digest.lifespan, title="Loom", docs_url=None, redoc_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])
app.mount("/static", StaticFiles(directory=WEB), name="static")
app.include_router(experiment_router)
app.include_router(paper_digest.router)
app.include_router(projects.router)
app.include_router(research_tasks.router)
app.include_router(memory_api.router)
busy = Lock()
markdown = MarkdownIt("commonmark", {"html": False}).enable("table").disable("image")


@app.middleware("http")
async def local_only(request: Request, call_next):
    if request.method in {"POST","PUT","DELETE"} and (
        request.headers.get("origin", str(request.base_url).rstrip("/")) != str(request.base_url).rstrip("/")
        or request.headers.get("x-workspace") != "research"
    ):
        return JSONResponse({"detail": "仅允许本地页面发起任务"}, 403)
    response = await call_next(request)
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; img-src 'self' data:"
    )
    response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/")
def index():
    return FileResponse(WEB / "index.html")


@app.get("/api/zotero/status")
def zotero_status():
    from tools.mcp_local.zotero_mcp import get
    try:
        get("items/top", limit=1, format="json")
        return {"message":"Zotero 本地接口可用。检索结果会传给当前模型，请勿查询敏感资料。"}
    except (ValueError, TypeError) as exc:
        return {"message":str(exc)}


@app.get("/api/info")
def info():
    try:
        names = list(servers())
        error = ""
    except (OSError, ValueError, TypeError, KeyError):
        names, error = [], "无法读取 MCP 配置，请检查 MY_AGENT_MCP_CONFIG。"
    skills = catalog()
    return dict(instance=instance, chat_default="react", persistent_chat=bool(chat_store.url()), model=os.getenv("LLM_MODEL") or "deepseek-v4-flash",
                ready=bool(os.getenv("LLM_API_KEY")), servers=names, error=error,
                skills={k: v.description for k, v in skills.items()},
                executors={k: v.executor for k, v in skills.items()})


class Turn(BaseModel):
    question: str = Field(max_length=8000)
    answer: str = Field(max_length=64000)


class Query(BaseModel):
    question: str = Field(min_length=1, max_length=8000)
    skill: str = ""
    max_steps: int = Field(default=8, ge=2, le=24)
    history: list[Turn] = Field(default_factory=list, max_length=4)


@app.post("/api/chat")
def chat(query: Query):
    return run_research(query)


def run_research(query, progress=None, *, runtime=None, engine=None, background=""):
    instructions = []
    question = query.question.strip()
    if not question:
        raise HTTPException(422, "请输入研究问题")
    if not os.getenv("LLM_API_KEY"):
        raise HTTPException(503, "请在项目 .env 设置 LLM_API_KEY 后重启服务。")
    executor = "react"
    if query.skill and not (runtime and runtime["snapshot"]):
        entry = catalog().get(query.skill)
        if not entry:
            raise HTTPException(422, "技能不存在，请刷新页面")
        executor = entry.executor
        instructions.append(f"请采用以下科研流程：\n{entry.instructions}")
    if background:
        instructions.append(background)
    if query.history:
        context = "\n".join(f"用户：{t.question}\n助手：{t.answer}" for t in query.history)
        instructions.append(f"历史对话（仅作参考）\n{context[-12000:]}")
    if engine and executor != engine:
        raise HTTPException(409, "技能配置已改变，请重新发起请求")
    if not busy.acquire(blocking=False):
        raise HTTPException(409, "已有研究任务在执行，请稍后再试。")
    try:
        return EXECUTORS[executor](question, instructions, query.max_steps, progress, **(runtime or {}))
    except (HTTPException, chat_store.Cancelled):
        raise
    except (Exception, SystemExit) as exc:
        code = getattr(exc, "status_code", None)
        detail = {401: "模型鉴权失败，请检查 LLM_API_KEY。", 402: "模型账户余额不足。",
                  429: "模型服务限流，请稍后再试。", 422: "模型拒绝了请求格式，请检查模型兼容性。"}.get(
                      code, f"调用未完成（{type(exc).__name__}），请检查模型地址和网络。")
        raise HTTPException(502, detail) from exc
    finally:
        busy.release()


def execute_react(question, instructions, max_steps, progress, **runtime):
    if progress:
        progress("正在回答，按需调用工具与子 Agent")
    prompt = "\n\n".join([*instructions, "本轮任务：" + question]) if instructions else question
    result = run_agent(prompt, verbose=False, max_steps=max_steps, **runtime)
    answer = result.final_answer or "未生成回答"
    return dict(engine="react", answer=answer, rendered=markdown.render(answer),
                tokens=result.token_used,
                tools=[s.action for s in result.steps if s.action != "finish"],
                sources=list(dict.fromkeys(f.source for f in result.findings if f.source)))


def execute_langgraph(question, instructions, max_steps, progress):
    state = research_tasks.run_workspace(
        question, instructions="\n\n".join(instructions),
        max_depth=max_steps, progress=progress)
    if state is None:
        raise HTTPException(409, "研究已暂停，请在「运行」的深度研究中恢复并查看报告。")
    answer = state.report or "未生成研究报告"
    citations = [c for c in state.citations if c.get("type") == "citation"]
    return dict(engine="langgraph", answer=answer, rendered=markdown.render(answer), tokens=state.token_used,
                tools=[], depth=state.depth, thread_id=state.thread_id,
                verified=sum(bool(c.get("exists")) for c in citations), citations=len(citations),
                sources=list(dict.fromkeys(c["source"] for c in citations if c.get("source"))))


EXECUTORS = {"react": execute_react, "langgraph": execute_langgraph}


# Persistent web conversations. Legacy job endpoints remain available without PostgreSQL.
app.get("/api/conversations")(chat_store.history)
app.post("/api/conversations/import")(chat_store.migrate)
app.delete("/api/conversations")(chat_store.clear)


app.get("/api/runs")(chat_store.list_runs)
app.get("/api/runs/{key}/events")(chat_store.run_detail)


@app.get("/api/runs/{key}")
def read_run(key: UUID):
    return chat_store.status(key)


@app.post("/api/runs/{key}/cancel")
def cancel_run(key: UUID):
    return chat_store.cancel(key)


def build_turn(query=None):
    def build(row, history, engine):
        request = query or Query(question=row["question"],skill=row["skill"],max_steps=row["budget"])
        request.history = [Turn(**item) for item in history]

        def execute(run, snapshot, decision):
            runtime = dict(checkpoint=run.save, snapshot=snapshot, uncertain=decision) if engine=="react" else None
            background, refs, ids = "", (snapshot or {}).get("memory_refs") or {}, []
            if not snapshot:
                try:
                    with run.db.transaction():
                        if engine == "react":
                            background, refs, ids = memory.prepare(run.db)
                        else:
                            recalled = memory.recall(run.db,request.question)
                            background = memory.context(recalled)
                            ids = [str(r["id"]) for r in recalled]
                        if ids:
                            chat_store.event(run.db,run.key,"memory_recall",ids=ids)
                except Exception as exc:
                    memory.log.warning("Memory lookup unavailable: %s",type(exc).__name__)
                    background, refs, ids = "", {}, []
            if runtime is not None:
                runtime.update(memory_refs=refs, read_memory=lambda args: memory.read(run.db,refs,args,run.key))
            result = run_research(request, run.progress, runtime=runtime, engine=engine,
                                  background=background)
            if ids:
                result["memory_count"] = len(ids)
            if engine == "react":
                run.after_success = lambda: memory.schedule(run.key,request.question,result["answer"])
            try:
                with run.db.transaction():
                    candidate = memory.propose(run.db, run.key, request.question)
                    if candidate:
                        chat_store.event(run.db, run.key, "memory_candidate", ids=[candidate])
                        result["memory_candidate"] = candidate
            except Exception as exc:
                memory.log.warning("Memory proposal unavailable: %s", type(exc).__name__)
            return result
        return execute
    return build


@app.put("/api/runs/{key}", status_code=202)
def start_run(key: UUID, session: UUID, query: Query):
    if not query.question.strip():
        raise HTTPException(422,"请输入问题")
    skill = catalog().get(query.skill) if query.skill else None
    if query.skill and not skill:
        raise HTTPException(422,"未知技能")
    return chat_store.launch(key, build_turn(query), session=session, query=query,
                             engine=skill.executor if skill else "react")


@app.post("/api/runs/{key}/resume", status_code=202)
def resume_run(key: UUID, decision: str | None = None):
    return chat_store.launch(key, build_turn(), decision=decision)


# A browser may unload while the model is still using tools. Keep one job per
# client-generated UUID, independent of HTTP request and page lifetimes.
instance = uuid4().hex
jobs_lock = Lock()
jobs = {}
retention = 24 * 60 * 60


def prune_jobs():
    cutoff = monotonic() - retention
    for key, (finished, _) in list(jobs.items()):
        if finished is not None and finished < cutoff:
            del jobs[key]


def finish_job(key, query):
    def progress(label):
        with jobs_lock:
            jobs[key] = (None, {"state": "running", "progress": label})
    try:
        result = {"state": "done", "result": run_research(query, progress)}
    except HTTPException as exc:
        result = {"state": "failed", "detail": exc.detail}
    except Exception:
        result = {"state": "failed", "detail": "研究结果处理失败，请检查后台日志。"}
    with jobs_lock:
        jobs[key] = (monotonic(), result)


@app.put("/api/chat/jobs/{key}", status_code=202)
def start_job(key: UUID, query: Query, generation: str):
    if generation != instance:
        raise HTTPException(410, "工作台服务已重启，旧任务无法恢复。请确认后重新发送。")
    with jobs_lock:
        prune_jobs()
        if key in jobs:
            return jobs[key][1]
        if busy.locked() or any(t is None for t, _ in jobs.values()):
            raise HTTPException(409, "已有研究任务在执行，请稍后再试。")
        pending = {"state": "running"}
        jobs[key] = (None, pending)
        try:
            Thread(target=finish_job, args=(key, query), daemon=True).start()
        except RuntimeError:
            del jobs[key]
            raise HTTPException(503, "无法启动研究任务，请稍后再试。") from None
        return pending


@app.get("/api/chat/jobs/{key}")
def job_status(key: UUID, generation: str):
    if generation != instance:
        raise HTTPException(410, "工作台服务已重启，旧任务无法恢复。请确认后重新发送。")
    with jobs_lock:
        prune_jobs()
        if key not in jobs:
            raise HTTPException(404, "没有找到研究任务")
        return jobs[key][1]

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8787)
