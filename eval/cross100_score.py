"""Offline scoring and independent gold reconstruction for CrossAudit100."""
import argparse
from fractions import Fraction as F
import json
from pathlib import Path
import re
from unittest.mock import patch

from eval.cross100 import prepare, OUT, DIR, KINDS, ROOT
from eval import audit100_score as scoring

SNAP = ROOT/"eval/cross100-evidence.json"
ARMS = ("basic","scoped")


def validate(row):
    targets = row["query"].split("仅考虑批次 ")[1].split("。")[0].split(",")
    notes = {}
    for note in row["notes"]:
        content = note["content"]
        k, ver, status = content.split("，")[0].split()
        if ver=="v2" and status=="有效" and k in targets:
            fields = re.findall(r"\d+(?:\.\d+)?",content.split("正式主分 ")[1])
            notes[k] = (re.search(r"REP-\d+",content)[0],list(map(F,fields[:5])))
    reports, lines, x, y = [], [], [], []
    for no, line in enumerate(row["excerpt"].splitlines()[1:],2):
        k, ver, state, *vals = line.split()
        if k not in notes or (ver,state)!=("v2","有效"):
            continue
        code, left = notes[k]
        right = list(map(F,vals))
        if row["kind"]=="latency" and (left[-1]>50 or right[-1]>50):
            continue
        x.append(left)
        y.append(right)
        reports.append(code)
        lines.append(no)

    def aggregate(data):
        scores, bases, transfer, sizes, _ = zip(*data)
        n = len(data)
        return dict(weighted=sum(a*b/sum(sizes) for a,b in zip(scores,sizes)),
                    latency=sum(scores)/n,
                    relative=100*sum((a-b)/b for a,b in zip(scores,bases))/n,
                    transfer=sum(transfer)*100/sum(scores),
                    balanced=sum(2/(1/a+1/b) for a,b in zip(scores,transfer))/n)[row["kind"]]
    diff = aggregate(x)-aggregate(y)
    gold = row["gold"]
    assert sorted(reports)==gold["reports"] and lines==gold["lines"]
    assert abs(float(diff)-gold["delta"])<1e-9
    assert gold["result"]==("higher" if diff>0 else "lower" if diff<0 else "equal")


def score(rows, saved):
    trials = {}
    for row in rows:
        key = row["id"]
        trials[key] = {}
        for arm in ARMS:
            raw = saved["trials"][key][arm] if saved else scoring.load(OUT/f"{key}-{arm}.json")
            scoring.verify(row,raw,arm)
            if not scoring.structured(raw["answer"]):
                raw["answer"] = ""
                scoring.verify(row,raw,arm)
            trials[key][arm] = raw
    pairs = list(trials.values())
    with patch.object(scoring,"KINDS",KINDS):
        comparison = scoring.paired(pairs,*ARMS)
    budgets = {str(cap): {arm: sum(p[arm]["passed"] and sum(u[2] for u in p[arm]["usage"])<=cap
                                   for p in pairs) for arm in ARMS} for cap in (16000,32000)}
    return dict(offline_budgets=budgets,manifest=scoring.load(DIR/"manifest.json"),trials=trials,
                overall=scoring.metric(pairs,ARMS),comparison=comparison,
                by_kind={k:scoring.metric([p for p in pairs if p["basic"]["kind"]==k],ARMS)
                         for k in KINDS})


def render(report,rows):
    template = Path(__file__).with_name("audit100_template.html").read_text(encoding="utf8")
    for before,after in [
        ("AUDIT 100","CROSS AUDIT 100"),("10 类任务","5 类任务"),("每类 10 题","每类 20 题"),
        ("<th>当前 Loom</th>",""),('<option value="fixed">当前版失败</option>',""),
        ("'fixed',",""),("'当前 Loom',",""),("精简实验组","Loom 实验版"),("精简组失败","Loom 失败"),
        ("精简组在看到首轮错误后设计，用于探索，不代表独立泛化结果。",
         "基础组全量注入 40 条记录，Loom 用索引按需加载与专项科研流程。仅评估合成核查任务。"),
        ("labels={weighted:", "labels={latency:'双侧时延筛选',balanced:'调和均值',weighted:"),
        ("repeat(3,", "repeat(2,")]:
        template = template.replace(before,after)
    a = template.index("$('#take').textContent")
    b = template.index("for(let [k,v]",a)
    template = template[:a]+"""$('#take').textContent='相对基础组，Loom 解决率变化 '+data.comparison.pass_diff_pp+' 个百分点，Token 节省 '+data.comparison.token_reduction_pct+'%。'
for(const [cap,v] of Object.entries(data.offline_budgets))add($('main').insertBefore(document.createElement('div'),document.querySelector('h2')),'p','离线统计 · 单题累计不超过 '+cap+' Token 且答对的题数：基础组 '+v.basic+'，Loom '+v.scoped+'。')
""" + template[b:]
    tasks = [dict(r,domain=r["notes"][0]["content"].split("。")[1].split("，")[0],
                  notes=[n["content"] for n in r["notes"]]) for r in rows]
    payload = json.dumps(dict(report,tasks=tasks),ensure_ascii=False).replace("<","\\u003c")
    (OUT/"comparison.html").write_text(template.replace("__PAYLOAD__",payload),encoding="utf8")


if __name__=="__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--validate",action="store_true")
    cli.add_argument("--export",action="store_true")
    cli.add_argument("--html",action="store_true")
    args = cli.parse_args()
    rows = prepare()
    for row in rows:
        validate(row)
    print("Validated",len(rows))
    if not args.validate:
        saved = None if args.export else scoring.load(SNAP)
        result = score(rows,saved)
        if saved and saved!=result:
            raise ValueError("Snapshot changed")
        if args.export:
            SNAP.write_text(json.dumps(result,ensure_ascii=False,indent=1)+"\n",encoding="utf8")
        if args.html:
            render(result,rows)
        print(result["overall"])
        print(result["comparison"],result["offline_budgets"])
        for kind,stats in result["by_kind"].items():
            print(kind,[s["passed"] for s in stats.values()])
