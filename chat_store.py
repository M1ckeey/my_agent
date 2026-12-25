"""PostgreSQL-backed workspace turns. One locked connection per live run."""
import os
from threading import Thread
from uuid import UUID, uuid4

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from fastapi import HTTPException
from pydantic import BaseModel, Field

DDL = """
CREATE TABLE IF NOT EXISTS loomind_chat_runs (
 id uuid PRIMARY KEY, session_id uuid NOT NULL, seq bigserial UNIQUE,
 question text NOT NULL, skill text NOT NULL, budget int NOT NULL,
 engine text NOT NULL, status text NOT NULL, result jsonb,
 detail text, progress text, cancel boolean NOT NULL DEFAULT false,
 phase text, pending_tool text, model_turn int, updated timestamptz DEFAULT now()
);
CREATE INDEX IF NOT EXISTS loomind_chat_session ON loomind_chat_runs(session_id,seq);
CREATE TABLE IF NOT EXISTS loomind_chat_checkpoints (
 seq bigserial PRIMARY KEY, run_id uuid REFERENCES loomind_chat_runs(id) ON DELETE CASCADE,
 created timestamptz DEFAULT now(), payload jsonb NOT NULL
);
CREATE INDEX IF NOT EXISTS loomind_chat_latest ON loomind_chat_checkpoints(run_id,seq DESC);
ALTER TABLE loomind_chat_runs
 ADD COLUMN IF NOT EXISTS created_at timestamptz DEFAULT now(),
 ADD COLUMN IF NOT EXISTS started_at timestamptz,
 ADD COLUMN IF NOT EXISTS completed_at timestamptz,
 ADD COLUMN IF NOT EXISTS stop_reason text,
 ADD COLUMN IF NOT EXISTS recovered_from_run_id uuid REFERENCES loomind_chat_runs(id),
 ADD COLUMN IF NOT EXISTS source text DEFAULT 'chat',
 ADD COLUMN IF NOT EXISTS source_id text,
 ADD COLUMN IF NOT EXISTS mode text DEFAULT 'normal',
 ADD COLUMN IF NOT EXISTS scheduled_for timestamptz,
 ADD COLUMN IF NOT EXISTS triggered_at timestamptz,
 ADD COLUMN IF NOT EXISTS root_seq bigint,
 ADD COLUMN IF NOT EXISTS tokens bigint DEFAULT 0;
CREATE VIEW loomind_runs AS
 SELECT id,session_id AS conversation_id,
    CASE WHEN status='done' THEN 'completed' ELSE status END AS status,
    question AS user_message,created_at,started_at,updated AS updated_at,completed_at,
    CASE WHEN status='failed' THEN detail END AS error,stop_reason,recovered_from_run_id,
    source,source_id,scheduled_for,triggered_at,mode
 FROM loomind_chat_runs;
CREATE INDEX IF NOT EXISTS loomind_active_runs ON loomind_chat_runs(id) WHERE status='running';
CREATE UNIQUE INDEX IF NOT EXISTS loomind_single_recovery ON loomind_chat_runs(recovered_from_run_id);
CREATE TABLE IF NOT EXISTS loomind_run_events(
 sequence bigserial PRIMARY KEY, run_id uuid NOT NULL REFERENCES loomind_chat_runs(id) ON DELETE CASCADE,
 type text NOT NULL, event_time timestamptz DEFAULT now(), step int, data_json jsonb NOT NULL
);
CREATE INDEX IF NOT EXISTS loomind_event_run ON loomind_run_events(run_id,sequence);
CREATE TABLE IF NOT EXISTS loomind_run_checkpoints(
 run_id uuid PRIMARY KEY REFERENCES loomind_chat_runs(id) ON DELETE CASCADE,
 conversation_id uuid NOT NULL, sequence bigint NOT NULL, event_cursor bigint NOT NULL DEFAULT 0, data_json jsonb NOT NULL,
 created_at timestamptz DEFAULT now(), updated_at timestamptz DEFAULT now()
);
UPDATE loomind_chat_runs SET created_at=updated, started_at=updated,
 completed_at=CASE WHEN status!='running' THEN updated END,
 source=CASE WHEN engine='legacy' THEN 'import' ELSE 'chat' END,
 tokens=COALESCE((result->>'tokens')::bigint,0)
 WHERE root_seq IS NULL;
INSERT INTO loomind_run_checkpoints(run_id,conversation_id,sequence,data_json,created_at,updated_at)
 SELECT DISTINCT ON (r.id) r.id,r.session_id,COALESCE((c.payload->>'turn')::bigint,0),c.payload,c.created,c.created
 FROM loomind_chat_runs r JOIN loomind_chat_checkpoints c ON c.run_id=r.id
 WHERE r.engine='react' ORDER BY r.id,c.seq DESC
 ON CONFLICT DO NOTHING;
"""
# A lost connection releases its session lock even after a hard process exit.
SELECT = """
SELECT id,session_id,seq,question,skill,budget,engine,result,detail,progress,
       phase,pending_tool,model_turn,cancel,created_at,started_at,completed_at,updated,stop_reason,
       recovered_from_run_id,tokens,source,mode,COALESCE(root_seq,seq) AS position,
       EXISTS(SELECT 1 FROM loomind_run_checkpoints cp WHERE cp.run_id=r.id) AS saved,
       (SELECT id FROM loomind_chat_runs child WHERE child.recovered_from_run_id=r.id) AS child_id,
       status
FROM loomind_chat_runs AS r
"""


def url():
    return os.getenv("RESEARCH_DATABASE_URL") or os.getenv("DATABASE_URL")


def connect():
    if not url():
        raise HTTPException(503, "未配置对话数据库")
    try:
        db = psycopg.connect(url(), autocommit=True, row_factory=dict_row, connect_timeout=5)
        try:
            if not db.execute("SELECT to_regclass('loomind_run_events') AS name").fetchone()["name"]:
                with db.transaction():
                    db.execute("SELECT pg_advisory_xact_lock(1280266061)")
                    if not db.execute("SELECT to_regclass('loomind_run_events') AS name").fetchone()["name"]:
                        db.execute(DDL)
            # Persist orphaned runs once. A live worker owns its session lock
            # before inserting the row and releases it after the terminal commit.
            db.execute("""WITH stopped AS (
                UPDATE loomind_chat_runs AS r SET status='interrupted',stop_reason='host_restart',
                    completed_at=updated,progress=NULL
                WHERE status='running' AND NOT EXISTS (
                    SELECT FROM pg_locks WHERE locktype='advisory' AND granted AND objsubid=1
                    AND database=(SELECT oid FROM pg_database WHERE datname=current_database())
                    AND classid::bigint=((hashtextextended('chat:'||r.id::text,0)>>32)&4294967295)
                    AND objid::bigint=(hashtextextended('chat:'||r.id::text,0)&4294967295)
                ) RETURNING id,model_turn
            ) INSERT INTO loomind_run_events(run_id,type,step,data_json)
              SELECT id,'interrupted',model_turn,'{}' FROM stopped""")
            return db
        except Exception:
            db.close()
            raise
    except psycopg.Error:
        raise HTTPException(503, "无法连接对话数据库，请检查 PostgreSQL 服务和权限。") from None


def public(row):
    status = row["status"]
    can_resume = row["saved"] and not row["child_id"] and row["engine"] == "react" and status in ("cancelled","failed","interrupted")
    detail = row["detail"]
    if status == "interrupted":
        detail = "服务中断，可继续执行。" if can_resume else "服务中断。"
        if row["engine"]=="langgraph":
            detail = "服务中断，请在「运行」的深度研究中查看进度。"
    return dict(id=str(row["id"]),question=row["question"],skill=row["skill"],
                session_id=row["session_id"],created_at=row["created_at"],updated=row["updated"],
                started_at=row["started_at"],completed_at=row["completed_at"],tokens=row["tokens"],
                recovered_from_run_id=row["recovered_from_run_id"],child_id=row["child_id"],
                stop_reason=row["stop_reason"] or ("host_restart" if status=="interrupted" else None),
                saved=row["saved"],mode=row["mode"],source=row["source"],
                budget=row["budget"], engine=row["engine"], state=status, cancel=row["cancel"],
                progress="正在取消，等待当前调用结束…" if row["cancel"] and status=="running" else row["progress"],
                detail=detail, result=row["result"], resumable=can_resume,
                uncertain=row["pending_tool"] if row["phase"]=="inflight" else None,
                phase=row["phase"], turn=row["model_turn"])


def history():
    with connect() as db:
        sessions = {}
        for row in db.execute(SELECT+" ORDER BY position"):
            if row["child_id"]:
                continue
            sid = str(row["session_id"])
            session = sessions.setdefault(sid, dict(id=sid,title=row["question"][:48],turns=[]))
            session.update(skill=row["skill"], budget=row["budget"], seq=max(session.get("seq",0),row["seq"]))
            session["turns"].append(public(row))
        return sorted(sessions.values(), key=lambda c:c["seq"], reverse=True)


def status(key):
    with connect() as db:
        row = db.execute(SELECT+" WHERE id=%s", (key,)).fetchone()
        if not row:
            raise HTTPException(404, "未找到该对话任务")
        return public(row)


class ImportedTurn(BaseModel):
    id: UUID
    session_id: UUID
    question: str = Field(max_length=8000)
    answer: str = ""
    skill: str = ""
    budget: int = Field(8,ge=2,le=24)
    depth: int | None = None
    thread_id: str | None = None
    citations: int = 0
    verified: int = 0
    tokens: int = 0
    sources: list[str] = Field(default_factory=list)
    tools: list[str] = Field(default_factory=list)


def migrate(turns: list[ImportedTurn]):
    with connect() as db, db.transaction():
        for t in turns:
            result = t.model_dump(exclude={"id","session_id","question","skill","budget"}, exclude_none=True)
            db.execute("""INSERT INTO loomind_chat_runs
                (id,session_id,question,skill,budget,engine,status,result,detail,source,completed_at)
                VALUES (%s,%s,%s,%s,%s,'legacy',%s,%s,%s,'import',now()) ON CONFLICT(id) DO NOTHING""",
                (t.id,t.session_id,t.question,t.skill,t.budget,
                 "done" if t.answer else "failed", Jsonb(result) if t.answer else None,
                 None if t.answer else "历史请求未完成，没有可用检查点。"))
    return {"ok":True}


def clear():
    with connect() as db, db.transaction():
        db.execute("LOCK TABLE loomind_chat_runs IN EXCLUSIVE MODE")
        if any(r["status"]=="running" for r in db.execute(SELECT)):
            raise HTTPException(409, "请先等待运行中的任务结束")
        db.execute("DELETE FROM loomind_chat_runs")
    return {"ok":True}


def cancel(key):
    with connect() as db:
        res = db.execute("""UPDATE loomind_chat_runs SET cancel=true WHERE id=%s
            AND status='running' AND engine='react'""",(key,))
        if not res.rowcount:
            raise HTTPException(409,"当前任务无法取消")
    return status(key)


def event(db, key, kind, step=None, **data):
    return db.execute("""INSERT INTO loomind_run_events(run_id,type,step,data_json)
        VALUES (%s,%s,%s,%s) RETURNING sequence""",
        (key,kind,step,Jsonb(data))).fetchone()["sequence"]


def list_runs():
    if not url():
        return []
    with connect() as db:
        return [public(row) for row in db.execute(
            SELECT.replace("engine,result,", "engine,NULL AS result,")+
            " ORDER BY seq DESC")]


def run_detail(key: UUID):
    with connect() as db:
        row = db.execute(SELECT+" WHERE id=%s",(key,)).fetchone()
        if not row:
            raise HTTPException(404,"运行记录不存在")
        events = db.execute("""SELECT type,step,event_time,sequence,
            data_json->>'tool' AS tool,data_json->>'tokens' AS tokens,
            data_json->>'decision' AS decision,data_json->>'inherited' AS inherited
            FROM loomind_run_events WHERE run_id=%s ORDER BY sequence""",(key,)).fetchall()
        checkpoint = db.execute("""SELECT updated_at, sequence, data_json->>'phase' AS phase,
            data_json->>'turn' AS turn FROM loomind_run_checkpoints WHERE run_id=%s""",(key,)).fetchone()
        return dict(run=public(row), events=events, checkpoint=checkpoint)


def recover(db, parent, key, decision):
    old = db.execute(SELECT+" WHERE id=%s",(parent,)).fetchone()
    if not old or not public(old)["resumable"]:
        raise HTTPException(409,"此任务无法恢复，或已有后续运行")
    # Retain the original model boundary. Replay only tool events after that boundary.
    cp = db.execute("""SELECT * FROM loomind_run_checkpoints WHERE run_id=%s""",(parent,)).fetchone()
    snapshot = cp["data_json"]
    db.execute("""INSERT INTO loomind_chat_runs
        (id,session_id,question,skill,budget,engine,status,started_at,recovered_from_run_id,
         root_seq,phase,model_turn,pending_tool,tokens,progress,mode,source,source_id)
        SELECT %s,session_id,question,skill,budget,engine,'running',now(),id,
         COALESCE(root_seq,seq),phase,model_turn,pending_tool,tokens,'正在恢复…',mode,source,source_id
         FROM loomind_chat_runs WHERE id=%s""",(key,parent))
    seq = event(db,key,"run_recovered",snapshot["turn"],parent=str(parent),decision=decision)
    db.execute("""INSERT INTO loomind_run_checkpoints(run_id,conversation_id,sequence,event_cursor,data_json)
        VALUES (%s,%s,%s,%s,%s)""",(key,old["session_id"],cp["sequence"],seq,Jsonb(snapshot)))
    tail = db.execute("""SELECT type,step,data_json FROM loomind_run_events
        WHERE run_id=%s AND sequence>%s AND type IN ('model_tools','tool_call','tool_result','answer')
        ORDER BY sequence""",(parent,cp["event_cursor"])).fetchall()
    state = snapshot["state"]
    for item in tail:
        kind, data = item["type"], item["data_json"]
        # A second interruption before the next boundary must keep the same journal.
        event(db,key,kind,item["step"],**dict(data,inherited=True))
        if kind=="model_tools":
            state["messages"].append(data["message"])
            state["token_used"]=data["tokens"]
            snapshot.update(phase="pending",pending=data["calls"],thought=data["thought"],retries=0)
        elif kind=="tool_call":
            snapshot["phase"]="inflight"
        elif kind=="tool_result":
            state["messages"].append(data["message"])
            state["steps"].append(data["step_data"])
            state["findings"]=data["findings"]
            snapshot["pending"].pop(0)
            snapshot.update(phase="tool_complete",compact=data["compact"])
        elif kind=="answer":
            state.update(final_answer=data["answer"],token_used=data["tokens"])
    if snapshot["phase"]=="inflight" and decision not in ("retry","skip"):
        raise HTTPException(409,"工具结果未知，请先选择重试或跳过")
    return snapshot


class Cancelled(Exception):
    pass


class Run:
    def __init__(self, db, key):
        self.db, self.key = db, key

    def progress(self, label):
        self.db.execute("UPDATE loomind_chat_runs SET progress=%s WHERE id=%s",(label,self.key))

    def save(self, data):
        phase, turn, state = data["phase"], data["turn"], data["state"]
        pending = data["pending"]
        tool = pending[0]["function"]["name"] if pending else None
        label = f"正在调用 {tool}" if tool else f"第 {turn} 步 · 等待模型回答"
        tokens = state["token_used"]
        with self.db.transaction():
            row = self.db.execute("SELECT cancel FROM loomind_chat_runs WHERE id=%s FOR UPDATE",
                                  (self.key,)).fetchone()
            if not row or (row["cancel"] and phase=="inflight"):
                raise Cancelled()
            if phase=="pending":
                event(self.db,self.key,"model_tools",turn,message=state["messages"][-1],
                      calls=pending,thought=data["thought"],tokens=tokens)
            if phase=="inflight":
                event(self.db,self.key,"tool_call",turn,tool=tool,call_id=pending[0]["id"])
            if phase in ("tool_complete","after_tools"):
                step = state["steps"][-1]
                event(self.db,self.key,"tool_result",turn-int(phase=="after_tools"),
                      tool=step["action"],message=state["messages"][-1],step_data=step,
                      findings=state["findings"],compact=data["compact"])
            if phase=="completed":
                event(self.db,self.key,"answer",turn,answer=state["final_answer"],tokens=tokens)
            if phase in ("before_model","after_tools"):
                seq = event(self.db,self.key,phase,turn-int(phase=="after_tools"),tokens=tokens)
                self.db.execute("""INSERT INTO loomind_run_checkpoints(run_id,conversation_id,sequence,event_cursor,data_json)
                    SELECT id,session_id,%s,%s,%s FROM loomind_chat_runs WHERE id=%s
                    ON CONFLICT(run_id) DO UPDATE SET sequence=excluded.sequence,
                    event_cursor=excluded.event_cursor,data_json=excluded.data_json,updated_at=now()""",
                    (turn-int(phase=="after_tools"),seq,Jsonb(data),self.key))
            self.db.execute("""UPDATE loomind_chat_runs SET phase=%s,model_turn=%s,pending_tool=%s,
                progress=%s,tokens=%s,updated=now() WHERE id=%s""",(phase,turn,tool,label,tokens,self.key))
        if row["cancel"]:
            raise Cancelled()

    def work(self, execute, snapshot, decision):
        with self.db:
            result, detail = None, None
            try:
                result = execute(self, snapshot, decision)
                state = "done"
            except Cancelled:
                state, detail = "cancelled", "已取消，进度已保存。"
            except (Exception,SystemExit) as exc:
                state = "failed"
                detail = exc.detail if isinstance(exc,HTTPException) else f"任务失败（{type(exc).__name__}）"
            with self.db.transaction():
                self.db.execute("""UPDATE loomind_chat_runs SET status=%s,result=%s,detail=%s,
                    updated=now(),completed_at=now(),stop_reason=%s,progress=NULL WHERE id=%s""",
                    (state,Jsonb(result) if result else None,detail,state,self.key))
                event(self.db,self.key,state)


def launch(key, build, *, session=None, query=None, engine=None, decision=None):
    db = connect()
    parent = key if query is None else None
    if parent:
        key = uuid4()
    try:
        acquired = db.execute("SELECT pg_try_advisory_lock(hashtextextended(%s,0)) AS ok",
                              ("chat:"+str(key),)).fetchone()["ok"]
        if not acquired:
            db.close()
            return status(key)
        snapshot = None
        with db.transaction():
            row = db.execute("SELECT * FROM loomind_chat_runs WHERE id=%s FOR UPDATE",
                             (parent or key,)).fetchone()
            if parent:
                snapshot = recover(db,parent,key,decision)
                session, engine = row["session_id"], "react"
            elif row:
                if row["session_id"]!=session or row["question"]!=query.question:
                    raise HTTPException(409,"任务标识冲突")
            else:
                db.execute("""INSERT INTO loomind_chat_runs
                    (id,session_id,question,skill,budget,engine,status,started_at)
                    VALUES(%s,%s,%s,%s,%s,%s,'running',now())""",
                    (key,session,query.question,query.skill,query.max_steps,engine))
                event(db,key,"run_started")
            if parent or not row:
                previous = db.execute("""SELECT question,left(result->>'answer',64000) AS answer
                  FROM loomind_chat_runs WHERE session_id=%s AND status='done'
                  AND COALESCE(root_seq,seq)<(SELECT COALESCE(root_seq,seq) FROM loomind_chat_runs WHERE id=%s)
                  ORDER BY COALESCE(root_seq,seq) DESC LIMIT 4""",(session,key)).fetchall()
                execute = build(row, list(reversed(previous)),engine)
        if not parent and row:
            db.close()
            return status(key)
        Thread(target=Run(db,key).work,args=(execute,snapshot,decision),daemon=True).start()
    except BaseException:
        db.close()
        raise
    return {"state":"running","id":str(key),"recovered_from_run_id":str(parent) if parent else None}
