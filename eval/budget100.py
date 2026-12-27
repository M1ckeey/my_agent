"""Prospective paired 16k trial. Budget chosen on CrossAudit100, fresh seeds."""
from types import SimpleNamespace
import argparse
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import json
import os
from unittest.mock import patch

from eval import cross100 as cross
from eval import cross100_score as grade

DIR = cross.ROOT/"eval/fixtures/budget100"
OUT = cross.ROOT/"eval/results/budget100"
CAP = 16000
runner = cross.trial.bench.runner
original_call = runner.model_call
generate = cross.generate


def fresh(i):
    row = generate(3000+i)
    key = f"D{i+1:03}"
    path = f"eval/fixtures/budget100/{key}.txt"
    row.update(id=key, path=path, query=row["query"].replace(row["path"],path))
    grade.validate(row)
    return row


def prepare():
    with patch.multiple(cross, DIR=DIR, OUT=OUT, generate=fresh):
        rows = cross.prepare()
    config = dict(cap=CAP,scope="cumulative provider input + output, reject overshoot",
                  calibration="CrossAudit100",seed_offset=3000,
                  policy=sha256(open(__file__,"rb").read()).hexdigest())
    path = DIR/"budget.json"
    if not path.exists():
        path.write_text(json.dumps(config,indent=2),encoding="utf8")
    if grade.scoring.load(path)!=config:
        raise ValueError("Changed policy")
    return rows


def budget_call(client,model,messages,tools,**kwargs):
    state = runner.ACTIVE.get()
    usage = state["usage"]
    left = CAP-sum(u[2] for u in usage)
    previous = usage[-1][0] if usage else 0
    # Reserve the last affordable turn for a direct answer in both arms.
    final = not tools or left < 2*previous+2200
    if final and tools:
        messages = [*messages,dict(role="user",content="预算仅剩最后一次回答。请直接计算并按原要求输出最终 JSON。")]
        tools = []
    state.setdefault("budget_log",[]).append([left,final])
    if left<=previous:
        state["stop"] = "insufficient"
        return SimpleNamespace(content="",tool_calls=[],total_tokens=0)
    msg = original_call(client,model,messages,tools)
    if usage[-1][2]>left:
        state["stop"] = "overrun"
        msg.content = ""
        msg.tool_calls = []
    return msg


def pair(row):
    with patch.object(cross,"OUT",OUT), patch.object(runner,"model_call",budget_call):
        cross.pair(row)


if __name__=="__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--live",action="store_true")
    rows = prepare()
    if cli.parse_args().live:
        os.environ.update(LLM_TEMPERATURE="0",LLM_INCLUDE_USAGE="1",LLM_MAX_RETRIES="0",LLM_RETRIES="0")
        with ProcessPoolExecutor(max_workers=6) as pool:
            list(pool.map(pair,rows))
        if any(not (OUT/f"{r['id']}-{arm}.json").exists() for r in rows for arm in grade.ARMS):
            raise RuntimeError("Incomplete trial")
