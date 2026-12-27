"""Offline locked-budget verification, including rejected calls in provider usage."""
import argparse
import json
from unittest.mock import patch
from eval.budget100 import prepare, OUT, DIR, CAP, grade, cross

SNAP = cross.ROOT/"eval/budget100-evidence.json"


def verify(row):
    left = CAP
    usage = row["usage"]
    log = row["budget_log"]
    if len(log)!=len(usage)+int(row.get("stop")=="insufficient"):
        raise ValueError("Budget trace length mismatch")
    for i,(remaining,final) in enumerate(log):
        previous = usage[i-1][0] if i else 0
        if remaining!=left or final!=(i==4 or left<2*previous+2200):
            raise ValueError("Policy mismatch "+row["id"])
        if i<len(usage):
            if left<=previous or usage[i][1]>1536:
                raise ValueError("Invalid call")
            left -= usage[i][2]
        elif left>previous:
            raise ValueError("Early stop")
    if (left<0)!=(row.get("stop")=="overrun") or (row.get("stop") and row["passed"]):
        raise ValueError("Invalid budget verdict")


def report(rows,saved):
    with patch.multiple(grade,DIR=DIR,OUT=OUT):
        data = grade.score(rows,saved)
    del data["offline_budgets"]
    data["policy"] = grade.scoring.load(DIR/"budget.json")
    for arm in grade.ARMS:
        runs = [p[arm] for p in data["trials"].values()]
        for r in runs:
            verify(r)
        stats = data["overall"][arm]
        stats.update(overrun=sum(r.get("stop")=="overrun" for r in runs),
                     insufficient=sum(r.get("stop")=="insufficient" for r in runs),
                     tokens_per_solve=round(stats["tokens"]/stats["passed"],1) if stats["passed"] else None)
    return data


def render(data,rows):
    with patch.object(grade,"OUT",OUT):
        grade.render(dict(data,offline_budgets={}),rows)
    path = OUT/"comparison.html"
    html = path.read_text(encoding="utf8").replace("CROSS AUDIT 100","LoomBench").replace("Loom · 科研任务对照实验","LoomBench · 科研证据核查评测")
    html = html.replace("核查实验结论，需要多少上下文？","每题 16,000 Token，能解决多少科研核查任务？")
    html = html.replace("仅评估合成核查任务。","预算参照旧题集选定。新数据沿用相同题型。两组按剩余额度提前收尾，超过预算判失败并计入用量。")
    html = html.replace("add(c,'pre',x.answer", "if(x.stop)add(c,'p',x.stop==='overrun'?'超出预算':'剩余预算不足');add(c,'pre',x.answer")
    path.write_text(html,encoding="utf8")


if __name__=="__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--export",action="store_true")
    cli.add_argument("--html",action="store_true")
    args = cli.parse_args()
    rows = prepare()
    saved = None if args.export else grade.scoring.load(SNAP)
    result = report(rows,saved)
    if saved and result!=saved:
        raise ValueError("Changed score")
    if args.export:
        SNAP.write_text(json.dumps(result,ensure_ascii=False,indent=1)+"\n",encoding="utf8")
    if args.html:
        render(result,rows)
    print(result["overall"],result["comparison"])
    for k,v in result["by_kind"].items():
        print(k,[a["passed"] for a in v.values()])
