"""Out-of-sample validation. No calls unless --live is supplied."""
import argparse
import json
import os
import time
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from unittest.mock import patch

from eval import audit100_run as bench
from eval.audit100_data import ROOT, generate
from eval.audit100_scoped import SYSTEM, FLOW
from tests.test_audit100 import reconstruct

DIR = ROOT/"eval/fixtures/audit100b"
OUT = ROOT/"eval/results/audit100b"
ARMS = ("fixed","scoped")


def records():
    for i in range(100):
        # Disjoint seed block, same distribution: every 50 rows repeats the topic order.
        row = generate(1000+i)
        key = f"B{i+1:03}"
        new_path = f"eval/fixtures/audit100b/{key}.txt"
        row["excerpt"] = row["excerpt"].replace(row["id"],key)
        row["query"] = row["query"].replace(row["path"],new_path)
        row.update(id=key,path=new_path,split="holdout")
        yield row


def cases(freeze=False):
    rows = list(records())
    if freeze:
        DIR.mkdir(parents=True,exist_ok=True)
    for r in rows:
        p = ROOT/r["path"]
        excerpt = r.pop("excerpt")
        if freeze and not p.exists():
            p.write_text(excerpt,encoding="utf8")
        if p.read_text(encoding="utf8")!=excerpt:
            raise ValueError("Changed excerpt")
        if not all(bench.check(json.dumps(reconstruct(r)),r["gold"]).values()):
            raise ValueError("Invalid gold "+r["id"])
    p = DIR/"dataset.jsonl"
    if freeze and not p.exists():
        p.write_text("".join(json.dumps(r,ensure_ascii=False)+"\n" for r in rows),encoding="utf8")
    if rows!=[json.loads(s) for s in p.read_text(encoding="utf8").splitlines()]:
        raise ValueError("Changed dataset")
    return rows


def pair(case):
    loop,runner = bench.loop,bench.runner
    idx = int(case["id"][1:])-1
    notes = case["notes"]
    for arm in (ARMS if (idx//10+idx%10)%2==0 else ARMS[::-1]):
        path = OUT/f"{case['id']}-{arm}.json"
        if path.exists():
            continue
        system,skill = (SYSTEM,FLOW) if arm=="scoped" else (loop.MAIN_SYSTEM,runner.SKILL)
        # Each process executes only one arm at a time; patches cannot cross tasks.
        with patch.object(loop,"to_openai_tools",lambda:runner.SCHEMA), \
             patch.object(loop,"run_tool",runner.restricted),patch.object(loop,"call_llm",runner.model_call), \
             patch.object(loop,"MAIN_SYSTEM",system+runner.RULE),patch.object(runner,"SKILL",skill), \
             patch.object(runner,"check",bench.check),patch("chat_store.event",lambda *a,**kw:None):
            for attempt in range(2):
                try:
                    row = runner.solve(case,notes,arm)
                    break
                except Exception as exc:
                    with (OUT/"errors.jsonl").open("a",encoding="utf8") as f:
                        f.write(json.dumps([case["id"],arm,type(exc).__name__])+"\n")
                    if getattr(exc,"status_code",None) in (401,402,403):
                        raise
                    if attempt:
                        return
                    time.sleep(2)
        path.write_text(json.dumps(row,ensure_ascii=False),encoding="utf8")
    print(case["id"],flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live",action="store_true",help="uses configured provider credits")
    args = parser.parse_args()
    rows = cases(freeze=True)
    runner = bench.runner
    manifest = dict(model=runner.MODEL,max_calls=runner.LIMIT,max_output_tokens=1536,
                    temperature=0,arms=ARMS,primary=["strict_pass","total_tokens"],
                    secondary=["calculator_calls","model_calls","evidence"],
                    fingerprint=sha256(repr((rows,runner.SCHEMA,runner.RULE,runner.SKILL,
                         bench.loop.MAIN_SYSTEM,SYSTEM,FLOW,runner.CUE,bench.check.__doc__)).encode()).hexdigest())
    dest = DIR/"manifest.json"
    rendered = json.dumps(manifest,indent=2)+"\n"
    if not dest.exists():
        dest.write_text(rendered,encoding="utf8")
    if dest.read_text(encoding="utf8")!=rendered:
        raise ValueError("Protocol drift")
    print("validated",len(rows),manifest["fingerprint"],flush=True)
    if not args.live:
        return
    os.environ.update(LLM_TEMPERATURE="0",LLM_INCLUDE_USAGE="1",LLM_MAX_RETRIES="0",LLM_RETRIES="0")
    OUT.mkdir(parents=True,exist_ok=True)
    with ProcessPoolExecutor(max_workers=4) as pool:
        list(pool.map(pair,rows))


if __name__=="__main__":
    main()
