"""Closed-book paired ReAct trials. No unrestricted local or remote tools."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextvars import ContextVar
from hashlib import sha256
import json
import os
import time
from unittest.mock import patch
from uuid import UUID

import psycopg
from psycopg.rows import dict_row

from agent import llm, loop, memory
from eval.loom24_data import ROOT, DIR, build
from tools import run_tool, to_openai_tools
from tools.research import catalog

OUT = ROOT/"eval/results/loom24"
MODEL = os.getenv("LLM_MODEL","deepseek-v4-flash")
LIMIT = 5
SCHEMA = to_openai_tools(only=["read_file","calculator"])
SKILL = catalog()["paper-reading"].instructions
CUE = "核对证据时按用户要求的字段逐字提取原文标识，如报告编号、论文 DOI 或版本号。区分对象名称、笔记索引与正式来源编号，不能相互替代；原文未给出时明确说明。"
ACTIVE = ContextVar("trial")
BASE = "你是个人科研助手。根据用户要求使用提供的工具核实资料并计算，信息充分时直接回答。只依据已有材料，保留可核查的证据。"
RULE = "\n闭卷评测只允许已列工具，指定论文通过 read_file 读取，无需检索或委派。最终严格按问题要求的 JSON 输出，优先于其他格式要求。"


def check(text, gold):
    try:
        answer = json.loads(text.strip().removeprefix("```json").removeprefix("```").removesuffix("```"))
        delta = answer["delta"]
        numeric = delta is None if gold["delta"] is None else (
            type(delta) in (int,float) and abs(delta-gold["delta"])<1e-6)
        lines, reports = answer["lines"], answer["reports"]
        return dict(direction=answer["result"]==gold["result"], numeric=numeric,
                    lines=isinstance(lines,list) and all(type(i) is int for i in lines) and sorted(lines)==gold["lines"],
                    reports=isinstance(reports,list) and sorted(reports)==sorted(gold["reports"]))
    except (TypeError,ValueError,KeyError,AttributeError):
        return dict.fromkeys(["direction","numeric","lines","reports"],False)


def restricted(name,arguments):
    trial = ACTIVE.get()
    trial["tools"].append([name,arguments])
    try:
        data = json.loads(arguments)
        if name=="read_file" and data["path"]==trial["path"] and set(data)<={"path","offset","limit"}:
            result = run_tool(name,arguments)
            if not result.startswith("错误"):
                trial["opened"] = True
            return result
        if name=="calculator":
            return run_tool(name,arguments)
    except (TypeError,ValueError,KeyError):
        pass
    return "请仅使用指定文件和可用工具。"


def model_call(client,model,messages,tools,**kwargs):
    trial = ACTIVE.get()
    if len(trial["usage"])>=LIMIT:
        raise RuntimeError("Model call limit")
    msg = llm.call_llm(client,model,messages,tools,max_tokens=1536)
    if not msg.usage_reported or not msg.input_tokens:
        raise RuntimeError("Missing model usage")
    trial["usage"].append([msg.input_tokens,msg.output_tokens,msg.total_tokens])
    return msg


def basic(task):
    messages = [dict(role="system",content=BASE+RULE),dict(role="user",content=task)]
    for turn in range(LIMIT):
        msg = model_call(llm.get_client(),MODEL,messages,SCHEMA if turn<LIMIT-1 else [])
        if not msg.tool_calls:
            return msg.content or ""
        messages.append(llm.assistant_message(msg))
        for c in msg.tool_calls:
            messages.append(dict(role="tool",tool_call_id=c.id,content=restricted(c.function.name,c.function.arguments)))
    return ""


def solve(case,notes,arm):
    trial = dict(id=case["id"],kind=case["kind"],arm=arm,path=case["path"],tools=[],usage=[],opened=False)
    ACTIVE.set(trial)
    url = os.getenv("TEST_POSTGRES_URL") or os.getenv("RESEARCH_DATABASE_URL") or os.environ["DATABASE_URL"]
    with psycopg.connect(url,row_factory=dict_row) as db:
        db.execute("CREATE TEMP TABLE loom_memories(id uuid,version int,kind text,status text,title text,summary text,content text,updated_at int)")
        db.execute("SET LOCAL search_path TO pg_temp")
        for i,n in enumerate(notes):
            db.execute("INSERT INTO loom_memories VALUES(%s,1,'note','active',%s,%s,%s,%s)",
                       (UUID(int=i+1),n["title"],n["summary"],n["content"],32-i))
        start = time.monotonic()
        if arm=="basic":
            background = memory.context(list(db.execute("SELECT * FROM loom_memories ORDER BY updated_at DESC")))
            answer = basic(background+"\n"+case["query"])
        else:
            def read(args):
                trial["tools"].append(["memory_read",args])
                return memory.read(db,refs,args,None)
            background,refs,_ = memory.prepare(db)
            if arm=="loom":
                background = background.replace(CUE,"")
            elif CUE not in background:
                raise ValueError("Memory guidance has changed")
            task = "请采用以下科研流程：\n"+SKILL+"\n"+background+"\n"+case["query"]
            state = loop.run_agent(task,verbose=False,model=MODEL,max_steps=LIMIT,
                                   memory_refs=refs,read_memory=read)
            answer = state.final_answer or ""
        trial["seconds"] = round(time.monotonic()-start,3)
    marks = check(answer,case["gold"])
    trial.update(answer=answer,marks=marks,passed=all(marks.values()) and trial["opened"])
    return trial


def run(split):
    os.environ.update(LLM_TEMPERATURE="0",LLM_INCLUDE_USAGE="1",LLM_MAX_RETRIES="0",LLM_RETRIES="0")
    holdout = split=="holdout"
    notes,cases = build(919241 if holdout else 240731)
    prefix = "holdout-" if holdout else ""
    for name,rows in [("notes",notes),("tasks",cases)]:
        if name=="tasks":
            for r in rows:
                if (ROOT/r["path"]).read_text(encoding="utf8")!=r.pop("excerpt"):
                    raise ValueError("Excerpt changed")
        if rows!=[json.loads(x) for x in (DIR/f"{prefix}{name}.jsonl").read_text(encoding="utf8").splitlines()]:
            raise ValueError("Dataset changed")
    OUT.mkdir(parents=True,exist_ok=True)
    config = dict(model=MODEL,limit=LIMIT,max_tokens=1536,temperature=0,
                  fingerprint=sha256(repr((notes,cases,SCHEMA,BASE,RULE,SKILL,loop.MAIN_SYSTEM)).encode()).hexdigest())
    manifest = OUT/(prefix+"manifest.json")
    if manifest.exists() and json.loads(manifest.read_text())!=config:
        raise ValueError("Archive previous results before changing the experiment")
    manifest.write_text(json.dumps(config,indent=2),encoding="utf8")

    def pair(case):
        # Balance order within each of the four task types.
        order = ["basic","loom"] if ((int(case["id"][1:])-1)//4)%2==0 else ["loom","basic"]
        if split!="pilot":
            order.insert(int(case["id"][1:])%3,"fixed")
        for arm in order:
            path = OUT/f'{case["id"]}-{arm}.json'
            if path.exists():
                continue
            row = solve(case,notes,arm)
            path.write_text(json.dumps(row,ensure_ascii=False,indent=2),encoding="utf8")
            print(case["id"],arm,row["passed"],row["marks"],sum(u[2] for u in row["usage"]),flush=True)

    with patch.object(loop,"to_openai_tools",lambda:SCHEMA),patch.object(loop,"run_tool",restricted), \
         patch.object(loop,"call_llm",model_call),patch.object(loop,"MAIN_SYSTEM",loop.MAIN_SYSTEM+RULE), \
         patch("chat_store.event",lambda *a,**kw:None), ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(pair,[q for q in cases if q["split"]==split]))


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--live",action="store_true",required=True,help="uses configured LLM credits")
    cli.add_argument("split",choices=["pilot","test","holdout"])
    run(cli.parse_args().split)
