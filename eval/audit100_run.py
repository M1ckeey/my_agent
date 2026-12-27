"""Run the two fixed configurations on isolated synthetic research tasks."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import os
import time
from unittest.mock import patch

from agent import loop
from eval import loom24_run as runner
from eval.audit100_data import ROOT, DIR, generate

OUT = ROOT/"eval/results/audit100"
ARMS = ("basic","fixed")


strict_check = runner.check


def check(text,gold):
    marks = strict_check(text,gold)
    if gold["delta"] is not None:
        try:
            val = json.loads(text.strip().removeprefix("```json").removeprefix("```").removesuffix("```"))["delta"]
            marks["numeric"] = type(val) in (int,float) and abs(val-gold["delta"])<=.0010000001
        except (ValueError,TypeError,AttributeError,KeyError):
            pass
    return marks


def dataset():
    rows = [json.loads(x) for x in (DIR/"dataset.jsonl").read_text(encoding="utf8").splitlines()]
    if len(rows)!=102:
        raise ValueError("Incomplete dataset")
    for i,r in enumerate(rows):
        expected = generate(i)
        if (ROOT/r["path"]).read_text(encoding="utf8")!=expected.pop("excerpt") or r!=expected:
            raise ValueError(f"Changed fixture {i}")
    return rows


def live(split):
    os.environ.update(LLM_TEMPERATURE="0",LLM_INCLUDE_USAGE="1",LLM_MAX_RETRIES="0",LLM_RETRIES="0")
    rows = dataset()
    OUT.mkdir(parents=True,exist_ok=True)
    config = dict(model=runner.MODEL,limit=runner.LIMIT,max_tokens=1536,temperature=0,
                  fingerprint=sha256(repr((rows,runner.SCHEMA,runner.BASE,runner.RULE,
                                    runner.SKILL,loop.MAIN_SYSTEM,runner.CUE)).encode()).hexdigest())
    manifest = OUT/"manifest.json"
    if manifest.exists() and json.loads(manifest.read_text())!=config:
        raise ValueError("Archive previous results before changing the experiment")
    manifest.write_text(json.dumps(config,indent=2),encoding="utf8")

    def pair(case):
        order = ARMS if ((int(case["id"][1:])-1)//10)%2==0 else ARMS[::-1]
        for arm in order:
            path = OUT/f'{case["id"]}-{arm}.json'
            if path.exists():
                continue
            for attempt in range(2):
                try:
                    row = runner.solve(case,case["notes"],arm)
                    break
                except Exception as exc:
                    status = getattr(exc,"status_code",None)
                    if status in (401,403,402):
                        raise
                    log = OUT/f'{case["id"]}-{arm}.errors'
                    with log.open("a",encoding="utf8") as f:
                        f.write(type(exc).__name__+" "+str(status)+"\n")
                    if attempt:
                        print("unfinished",path.name,type(exc).__name__,flush=True)
                        return
                    time.sleep(2)
            path.write_text(json.dumps(row,ensure_ascii=False),encoding="utf8")
            print(case["id"],arm,row["passed"],sum(u[2] for u in row["usage"]),flush=True)

    with patch.object(loop,"to_openai_tools",lambda:runner.SCHEMA),patch.object(loop,"run_tool",runner.restricted), \
         patch.object(loop,"call_llm",runner.model_call),patch.object(loop,"MAIN_SYSTEM",loop.MAIN_SYSTEM+runner.RULE), \
         patch.object(runner,"check",check),patch("chat_store.event",lambda *a,**kw:None), \
         ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(pair,[q for q in rows if q["split"]==split]))


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--live",action="store_true",required=True,help="uses configured LLM credits")
    cli.add_argument("split",choices=["pilot","test"])
    live(cli.parse_args().split)
