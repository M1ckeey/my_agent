"""Project-scoped notebook API. No automatic model or external calls."""
import json
import psycopg
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field

from experiments import database

router = APIRouter()


class Record(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class Project(Record):
    name: str = Field(min_length=1, max_length=100)
    goal: str = Field(default="", max_length=2000)


class Revision(Project):
    version: int = Field(ge=1)


class Entry(Record):
    kind: Literal["notes", "hypotheses", "memories"]
    content: str = Field(min_length=1, max_length=16000)
    paper_id: int | None = None
    source: str = Field(default="", max_length=500)


class Turn(Record):
    question: str = Field(min_length=1, max_length=8000)
    answer: str = Field(min_length=1, max_length=128000)


class Transcript(Record):
    turns: list[Turn] = Field(min_length=1, max_length=200)


def rows(db, sql, *args):
    result = db.execute(sql, args)
    names = [field[0] for field in result.description]
    return [dict(zip(names, row)) for row in result]


def require(db, pid):
    result = rows(db, "SELECT * FROM projects WHERE id=%s", pid)
    if not result:
        raise HTTPException(404, "找不到项目")
    return result[0]


@router.get("/projects")
def page():
    return FileResponse(Path(__file__).parent/"web"/"projects.html")


@router.get("/api/projects")
def projects():
    with database() as db:
        return rows(db, """SELECT p.*,
            (SELECT count(*) FROM experiments WHERE project_id=p.id) experiments,
            (SELECT count(*) FROM project_papers WHERE project_id=p.id) papers
            FROM projects p ORDER BY p.id DESC""")


@router.post("/api/projects",status_code=201)
def create(project: Project):
    with database() as db:
        try:
            key = db.execute("INSERT INTO projects(name,goal) VALUES(%s,%s) RETURNING id",
                             (project.name,project.goal)).fetchone()[0]
        except psycopg.IntegrityError:
            raise HTTPException(409, "已有同名项目") from None
        return require(db,key)


@router.put("/api/projects/{pid}")
def revise(pid: int, project: Revision):
    with database() as db:
        db.execute("SELECT id FROM projects WHERE id=%s FOR UPDATE",(pid,))
        old = require(db,pid)
        if project.version != old["version"]:
            raise HTTPException(409, "项目已变更，请刷新")
        try:
            db.execute("UPDATE projects SET name=%s,goal=%s,version=version+1 WHERE id=%s",
                       (project.name,project.goal,pid))
        except psycopg.IntegrityError:
            raise HTTPException(409,"已有同名项目") from None
        if project.name != old["name"]:
            db.execute("""UPDATE experiments SET body=jsonb_set(body::jsonb,'{project}',to_jsonb(%s::text))::text,version=version+1
                          WHERE project_id=%s""",(project.name,pid))
        return require(db,pid)


@router.get("/api/projects/{pid}")
def overview(pid:int):
    with database() as db:
        project = require(db,pid)
        for table in ("notes","hypotheses","memories","conversations"):
            project[table] = rows(db,f"SELECT * FROM {table} WHERE project_id=%s ORDER BY id DESC",pid)
        for item in project["conversations"]:
            item["turns"]=json.loads(item["turns"])
        project["papers"]=rows(db,"""SELECT p.* FROM papers p JOIN project_papers l ON l.paper_id=p.id
            WHERE l.project_id=%s ORDER BY p.id DESC""",pid)
        project["experiments"]=rows(db,"""SELECT id, body::jsonb->>'title' title,
            body::jsonb->>'status' status,body::jsonb->>'metrics' metrics
            FROM experiments WHERE project_id=%s ORDER BY id DESC""",pid)
        project["links"]=rows(db,"SELECT * FROM hypothesis_experiments WHERE project_id=%s",pid)
        project["runs"]=rows(db,"""SELECT r.*, reports.content FROM research_runs r
            LEFT JOIN reports USING(run_id) WHERE project_id=%s ORDER BY created DESC""",pid)
        for run in project["runs"]:
            run["findings"]=rows(db,"SELECT * FROM findings WHERE run_id=%s",run["run_id"])
        return project


@router.post("/api/projects/{pid}/papers/{issue}/{number}")
def collect(pid:int, issue:int, number:int):
    from paper_digest import report
    papers = report(issue)["papers"]
    if not 0<=number<len(papers):
        raise HTTPException(404,"论文不存在")
    return add_paper(pid,papers[number])


def add_paper(pid,p):
    with database() as db:
        require(db,pid)
        key = (p["paper"],p["version"])
        db.execute("INSERT INTO papers(arxiv,version,title,abstract) VALUES(%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                   (*key,p["title"],p["abstract"]))
        paper = db.execute("SELECT id FROM papers WHERE arxiv=%s AND version=%s",key).fetchone()[0]
        db.execute("INSERT INTO project_papers VALUES(%s,%s) ON CONFLICT DO NOTHING",(pid,paper))
        return {"paper_id":paper}


@router.post("/api/projects/{pid}/entries")
def entry(pid:int, item:Entry):
    with database() as db:
        require(db,pid)
        if item.paper_id is not None and item.kind!="notes":
            raise HTTPException(422,"仅笔记支持关联论文")
        if item.kind=="memories":
            if not item.source:
                raise HTTPException(422,"项目记忆需要填写来源")
            cur=db.execute("INSERT INTO memories(project_id,content,source) VALUES(%s,%s,%s) RETURNING id",
                           (pid,item.content,item.source))
        elif item.kind=="notes":
            try:
                cur=db.execute("INSERT INTO notes(project_id,content,paper_id) VALUES(%s,%s,%s) RETURNING id",
                               (pid,item.content,item.paper_id))
            except psycopg.IntegrityError:
                raise HTTPException(409,"只能关联本项目的论文") from None
        else:
            cur=db.execute("INSERT INTO hypotheses(project_id,content) VALUES(%s,%s) RETURNING id",(pid,item.content))
        return {"id":cur.fetchone()[0]}


@router.post("/api/projects/{pid}/hypotheses/{hid}/experiments/{eid}")
def link(pid:int,hid:int,eid:int):
    with database() as db:
        require(db,pid)
        try:
            db.execute("INSERT INTO hypothesis_experiments VALUES(%s,%s,%s) ON CONFLICT DO NOTHING",(pid,hid,eid))
        except psycopg.IntegrityError:
            raise HTTPException(409,"假设与实验必须属于同一项目") from None
        return {"linked":True}


@router.post("/api/projects/{pid}/conversations")
def archive(pid:int, data:Transcript):
    with database() as db:
        require(db,pid)
        db.execute("INSERT INTO conversations(project_id,title,turns) VALUES(%s,%s,%s) ON CONFLICT DO NOTHING",
                   (pid,data.turns[0].question[:80],json.dumps(data.model_dump()["turns"],ensure_ascii=False)))
        return {"saved":True}


def archive_run(pid,state):
    with database() as db:
        require(db,pid)
        cur=db.execute("INSERT INTO research_runs(run_id,project_id,thread_id,topic,status) VALUES(%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                       (state.run_id,pid,state.thread_id,state.topic,state.status))
        if cur.rowcount:
            db.cursor().executemany("INSERT INTO findings(run_id,content,source,source_type) VALUES(%s,%s,%s,%s)",
                           [(state.run_id,f.content,f.source,f.source_type) for f in state.findings])
            db.execute("INSERT INTO reports VALUES(%s,%s)",(state.run_id,state.report or ""))
        elif db.execute("SELECT project_id FROM research_runs WHERE run_id=%s",(state.run_id,)).fetchone()[0]!=pid:
            raise ValueError("该研究运行已归档至其他项目")


@router.delete("/api/projects/{pid}/hypotheses/{hid}/experiments/{eid}")
def unlink(pid:int,hid:int,eid:int):
    with database() as db:
        db.execute("DELETE FROM hypothesis_experiments WHERE project_id=%s AND hypothesis_id=%s AND experiment_id=%s",
                   (pid,hid,eid))
        return {"linked":False}
