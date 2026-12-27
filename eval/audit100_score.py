"""Audit all scored trials offline and export a synthetic-only reproducibility artifact."""
import argparse
from pathlib import Path
from collections import Counter
from itertools import combinations
import json
from random import Random

from eval.audit100_data import ROOT,KINDS
from eval.audit100_run import check,dataset,OUT,ARMS
from eval.loom24_score import compare,stats

SCOPED = OUT.with_name("audit100_scoped")
SNAPSHOT = ROOT/"eval/audit100-evidence.json"
ALL = (*ARMS,"scoped")


def load(path):
    return json.loads(path.read_text(encoding="utf8"))


def structured(answer):
    try:
        x = json.loads(answer.strip().removeprefix("```json").removeprefix("```").removesuffix("```"))
        return isinstance(x,dict) and set(x)>={"result","delta","reports","lines"}
    except (ValueError, TypeError):
        return False


def verify(case,row,arm):
    if (row["id"],row["arm"],row["kind"],row["path"])!=(case["id"],arm,case["kind"],case["path"]):
        raise ValueError("Trial key mismatch")
    if not 1<=len(row["usage"])<=5 or any(a<=0 or b<0 or a+b!=c for a,b,c in row["usage"]):
        raise ValueError("Usage missing or inconsistent")
    marks = check(row["answer"],case["gold"])
    if row["opened"] and not any(t[0]=="read_file" for t in row["tools"]):
        raise ValueError("Missing file access")
    if marks!=row["marks"] or row["passed"]!=(row["opened"] and all(marks.values())):
        raise ValueError("Stale score "+row["id"])
    return row


def metric(pairs,arms):
    result = {}
    for arm in arms:
        rows = [p[arm] for p in pairs]
        g = stats(rows)
        g["structured"] = sum(structured(r["answer"]) for r in rows)
        g["all_evidence"] = sum(r["marks"]["reports"] and r["marks"]["lines"] and r["opened"] for r in rows)
        g["all_values"] = sum(r["marks"]["direction"] and r["marks"]["numeric"] for r in rows)
        g["failed_ids"] = [r["id"] for r in rows if not r["passed"]]
        result[arm] = g
    return result


def paired(pairs,a,b):
    result = compare(pairs,a,b)
    # Stratified, paired bootstrap. Variability across tasks, not model reruns.
    strata = [[(sum(c[2] for c in row[a]["usage"]),sum(c[2] for c in row[b]["usage"]))
              for row in pairs if row[a]["kind"]==kind] for kind in KINDS]
    rng = Random(1428)
    estimates = []
    for _ in range(3000):
        samples = [v for group in strata for v in rng.choices(group,k=len(group))]
        estimates.append(100*(1-sum(x[1] for x in samples)/sum(x[0] for x in samples)))
    estimates.sort()
    result["token_savings_95"] = [round(estimates[i],2) for i in (75,2924)]
    return result


def grade(snapshot=None):
    data = dataset()
    if Counter(r["kind"] for r in data if r["split"]=="test")!=dict.fromkeys(KINDS,10):
        raise ValueError("Missing or unbalanced tasks")
    manifests = snapshot["manifests"] if snapshot else [load(p/"manifest.json") for p in (OUT,SCOPED)]
    if len({(m["model"],m["limit"],m["max_tokens"],m["temperature"]) for m in manifests})!=1:
        raise ValueError("Incompatible experimental conditions")
    raw,by_split = {},{"test":[],"pilot":[]}
    for case in data:
        key,split = case["id"],case["split"]
        pair = {}
        for arm in (ALL if split=="test" else ARMS):
            folder = SCOPED if arm=="scoped" else OUT
            row = snapshot["trials"][key][arm] if snapshot else load(folder/f"{key}-{arm}.json")
            verify(case,row,arm)
            # Never publish free-form fallback text, only the requested JSON outputs.
            if not structured(row["answer"]):
                row["answer"] = ""
                verify(case,row,arm)
            pair[arm] = row
        raw[key] = pair
        by_split[split].append(pair)
    test = by_split["test"]
    return dict(manifests=manifests,overall=metric(test,ALL),pilot=metric(by_split["pilot"],ARMS),
                paired=[paired(test,a,b) for a,b in combinations(ALL,2)],
                by_kind={k:metric([p for p in test if p["basic"]["kind"]==k],ALL) for k in KINDS},
                trials=raw)



def render(results):
    template = Path(__file__).with_name("audit100_template.html").read_text(encoding="utf8")
    tasks = []
    for r in dataset():
        if r["split"]!="test":
            continue
        keys = r["query"].split("仅考虑批次 ")[1].split("。")[0].split(",")
        notes = [n["content"] for n in r["notes"] if n["title"].split()[0] in keys]
        tasks.append(dict(r,notes=notes,excerpt=(ROOT/r["path"]).read_text(encoding="utf8")))
    payload = json.dumps(dict(results,tasks=tasks),ensure_ascii=False).replace("<","\\u003c")
    (OUT/"audit100.html").write_text(template.replace("__PAYLOAD__",payload),encoding="utf8")


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export",action="store_true",help="rebuild snapshot from local trajectories")
    parser.add_argument("--html",action="store_true",help="generate the offline dashboard")
    args = parser.parse_args()
    if args.export:
        results = grade()
        SNAPSHOT.write_text(json.dumps(results,ensure_ascii=False,indent=1)+"\n",encoding="utf8")
    else:
        results = grade(load(SNAPSHOT))
        if results!=load(SNAPSHOT):
            raise ValueError("Snapshot mismatch")
    if args.export or args.html:
        OUT.mkdir(parents=True,exist_ok=True)
        render(results)
    for arm,row in results["overall"].items():
        print(arm,row)
    for comparison in results["paired"]:
        print(comparison)
    for kind,group in results["by_kind"].items():
        print(kind,[s["passed"] for s in group.values()])
    for field in ("requests","tokens"):
        print(field,sum(r[field] for g in ["overall","pilot"] for r in results[g].values()))
