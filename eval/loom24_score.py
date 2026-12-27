"""Recompute all scores from answers. No network calls."""
import argparse
from collections import Counter
import json
from math import comb
from statistics import mean, median

from eval.loom24_data import DIR
from eval.loom24_run import OUT, check

ARMS = ("basic","loom")


def validate(case, r):
    if (r["id"],r["kind"],r["path"])!=(case["id"],case["kind"],case["path"]):
        raise ValueError("Mismatched case")
    if not 1<=len(r["usage"])<=5 or any(
        len(u)!=3 or u[0]<=0 or u[1]<0 or u[0]+u[1]!=u[2] for u in r["usage"]):
        raise ValueError("Invalid usage")
    marks = check(r["answer"],case["gold"])
    passed = r["opened"] and all(marks.values())
    if marks!=r["marks"] or passed!=r["passed"]:
        raise ValueError("Stale score: "+r["id"])
    return r


def stats(rows):
    calls = [u for r in rows for u in r["usage"]]
    amounts = [sum(u[2] for u in r["usage"]) for r in rows]
    return dict(n=len(rows), passed=sum(r["passed"] for r in rows),
                tokens=sum(amounts),mean_tokens=round(mean(amounts),1),
                median_tokens=median(amounts),input=sum(u[0] for u in calls),
                output=sum(u[1] for u in calls),requests=len(calls),
                mean_seconds=round(mean(r["seconds"] for r in rows),2),
                tool_calls=dict(Counter(name for r in rows for name,_ in r["tools"])),
                errors={k:sum(not r["marks"][k] for r in rows) for k in rows[0]["marks"]})


def compare(pairs,left,right):
    basic,loom = ([p[a] for p in pairs] for a in (left,right))
    base,exp = stats(basic),stats(loom)
    wins = sum(b["passed"] and not a["passed"] for a,b in zip(basic,loom))
    losses = sum(a["passed"] and not b["passed"] for a,b in zip(basic,loom))
    n = wins+losses
    exact = min(1,2*sum(comb(n,i) for i in range(min(wins,losses)+1))/2**n)
    return dict(reference=left,variant=right,win=wins,loss=losses,exact_mcnemar_p=exact,
                pass_diff_pp=round(100*(wins-losses)/len(pairs),2),
                token_reduction_pct=round(100*(1-exp["tokens"]/base["tokens"]),2),
                less_tokens=sum(sum(x[2] for x in b["usage"])<sum(x[2] for x in a["usage"])
                                for a,b in zip(basic,loom)))


def group(pairs,arms):
    return dict(stats={a:stats([p[a] for p in pairs]) for a in arms},
                comparisons=[compare(pairs,x,y) for x,y in
                             [("basic","loom"),("basic","fixed"),("loom","fixed")] if y in arms])


def report(snapshot=None):
    summaries, all_pairs = {}, []
    stored = iter(snapshot["pairs"]) if snapshot else None
    for prefix,total in [("",26),("holdout-",12)]:
        cases = [json.loads(x) for x in (DIR/f"{prefix}tasks.jsonl").read_text(encoding="utf8").splitlines()]
        if len(cases)!=total or len({r["id"] for r in cases})!=total:
            raise ValueError("Unexpected case IDs")
        for case in cases:
            pair = {}
            saved = next(stored) if stored else None
            arms = ARMS if case["split"]=="pilot" else (*ARMS,"fixed")
            for arm in arms:
                path = OUT/f'{case["id"]}-{arm}.json'
                row = saved[arm] if saved else json.loads(path.read_text(encoding="utf8"))
                if row["arm"]!=arm:
                    raise ValueError("Arm mismatch")
                pair[arm] = validate(case,row)
            all_pairs.append(dict(split=case["split"],**pair))
    for split,count in [("test",24),("holdout",12),("pilot",2)]:
        pairs = [p for p in all_pairs if p["split"]==split]
        if len(pairs)!=count:
            raise ValueError("Invalid split")
        arms = ARMS if split=="pilot" else (*ARMS,"fixed")
        categories = sorted(set(p["basic"]["kind"] for p in pairs))
        summaries[split] = dict(**group(pairs,arms),
            groups={k:group([p for p in pairs if p["basic"]["kind"]==k],arms) for k in categories})
    manifests = snapshot["manifests"] if snapshot else [json.loads((OUT/f"{p}manifest.json").read_text()) for p in ("","holdout-")]
    if len({m["model"] for m in manifests})!=1:
        raise ValueError("Model mismatch")
    return dict(manifests=manifests,summary=summaries,pairs=all_pairs)


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--snapshot",action="store_true",help="regrade the published answers offline")
    if cli.parse_args().snapshot:
        saved = json.loads((DIR.parents[1]/"loom24-evidence.json").read_text(encoding="utf8"))
        data = report(saved)
        if data!=saved:
            raise ValueError("Recomputed scores differ from snapshot")
    else:
        data = report()
        (OUT/"summary.json").write_text(json.dumps(data,indent=2,ensure_ascii=False),encoding="utf8")
    total = calls = 0
    for split,g in data["summary"].items():
        print(split)
        for arm,s in g["stats"].items():
            print(arm,s["passed"],s["tokens"],s["requests"],s["mean_seconds"],s["errors"])
            total += s["tokens"]
            calls += s["requests"]
        for c in g["comparisons"]:
            print(c["reference"],c["variant"],c["pass_diff_pp"],c["token_reduction_pct"],c["less_tokens"],c["exact_mcnemar_p"])
    print("tokens",total,"calls",calls)
