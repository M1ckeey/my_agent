"""CrossAudit100: versioned, paired synthetic experiment reconciliation."""
import argparse
import json
import os
from random import Random
from hashlib import sha256
from concurrent.futures import ProcessPoolExecutor
from statistics import mean
from unittest.mock import patch

from eval import audit100b as trial
from eval.audit100_scoped import SYSTEM
from eval.audit100_data import ROOT, DOMAINS, RULES

DIR = ROOT/"eval/fixtures/cross100"
OUT = ROOT/"eval/results/cross100"
KINDS = ["weighted","latency","relative","transfer","balanced"]
FLOW = """将任务拆成版本核对、匹配、筛选、统计和证据复查。按用户限定的实体、版本和状态从索引选笔记，合并读取，与论文同轮请求。逐项对齐两侧正式值、样本数、单位，先定入选集合，再按题意用 calculator 一条完整表达式计算最终差值。复核计算方向、入选集合和两侧来源逐一对应，引用实际行号。"""
TASKS = [
    "各侧分别按自身有效样本数加权求主分均值。",
    "另要求两侧延迟均不超过50ms，再分别求主分算术均值。",
    "分别求主分相对各自基线的提升百分比100*(主分/基线-1)，再在各侧取算术均值。",
    "各侧统计量为100*该侧所有入选迁移分之和/该侧所有入选主分之和。",
    "先在每侧逐批计算主分和迁移分的调和均值2ab/(a+b)，再在该侧取算术均值。"
]


def generate(i):
    rng = Random(825712+i)
    uid = f"C{i+1:03}"
    path = f"eval/fixtures/cross100/{uid}.txt"
    t = i%5
    domain = DOMAINS[(i//5+t)%5]
    keys = [f"K{x}" for x in rng.sample(range(100,999), 20)]
    ids = iter(rng.sample(range(100000,999999),40))
    notes, paper, selected = [], [], []
    def values(cost):
        return (rng.randrange(501,899)/10, rng.randrange(401,750)/10,
                rng.randrange(350,785)/10, rng.randrange(50,300), cost)
    for j,k in enumerate(keys):
        for v in [1,2]:
            status = "撤回" if v==2 and j==5 else "有效"
            code = f"REP-{next(ids)}"
            a,b,c,n,d = x = values(rng.randrange(51,70) if j==3 else rng.randrange(24,51))
            notes.append(dict(title=f"{k} v{v}",summary=status,kind="note",
                content=f"{k} v{v} {status}，正式报告编号 {code}。{domain}，独立验证。"
                        f"初测主分 {a-2:.1f}，初测迁移分 {c+2:.1f}。正式主分 {a}，基线 {b}，迁移分 {c}，"
                        f"有效样本数 {n}，延迟 {d}ms。预热不计入延迟；随机种子 {rng.randrange(10000)}。"))
            if j<9:
                state = "撤回" if v==2 and j==4 else "有效"
                y = values(rng.randrange(51,69) if j==2 and i%2 else rng.randrange(21,51))
                line = f"{k} v{v} {state} "+" ".join(map(str,y))
                paper.append(line)
                if j<6 and v==2 and state==status=="有效" and (t!=1 or max(x[-1],y[-1])<=50):
                    selected.append((code,line,x,y))
    rng.shuffle(notes)
    rng.shuffle(paper)
    targets = keys[:6]
    rng.shuffle(targets)
    def score(rows):
        if t==0:
            return sum(a*n for a,b,c,n,d in rows)/sum(r[3] for r in rows)
        if t==1:
            return mean(r[0] for r in rows)
        if t==2:
            return mean(100*(a/b-1) for a,b,c,n,d in rows)
        if t==3:
            return 100*sum(r[2] for r in rows)/sum(r[0] for r in rows)
        return mean(2*a*c/(a+c) for a,b,c,n,d in rows)
    delta = score([s[2] for s in selected])-score([s[3] for s in selected])
    gold = dict(result="higher" if delta>0 else "lower" if delta<0 else "equal", delta=delta,
                reports=sorted(s[0] for s in selected),lines=sorted(2+paper.index(s[1]) for s in selected))
    excerpt = "批次 版本 状态 主分 基线 迁移分 有效样本数 延迟(ms)\n"+"\n".join(paper)+"\n"
    query = (f"论文路径 {path}。仅考虑批次 {','.join(targets)}。只纳入实验与论文双方v2均有效的批次，"
             "撤回不得回退到v1。"+TASKS[t]+RULES)
    return dict(id=uid,path=path,kind=KINDS[t],notes=notes,excerpt=excerpt,query=query,gold=gold)


def pair(row):
    with patch.object(trial,"OUT",OUT), patch.object(trial,"ARMS",("basic","scoped")), \
         patch.object(trial,"FLOW",FLOW):
        trial.pair(row)


def prepare():
    rows = [generate(i) for i in range(100)]
    runner = trial.bench.runner
    assert runner.LIMIT==5 and runner.MODEL=="deepseek-v4-flash"
    digest = sha256(repr((rows,runner.SCHEMA,runner.BASE,runner.RULE,SYSTEM,FLOW,runner.CUE)).encode()).hexdigest()
    config = dict(model=runner.MODEL,temperature=0,max_calls=5,max_output_tokens=1536,
                  arms=["basic","scoped"],primary=["strict_pass","total_tokens"],fingerprint=digest)
    DIR.mkdir(parents=True,exist_ok=True)
    OUT.mkdir(parents=True,exist_ok=True)
    def freeze(path,data):
        if not path.exists():
            path.write_text(data,encoding="utf8")
        if path.read_text(encoding="utf8")!=data:
            raise ValueError(str(path))
    freeze(DIR/"manifest.json",json.dumps(config,indent=2))
    for row in rows:
        freeze(ROOT/row["path"],row["excerpt"])
    freeze(DIR/"dataset.jsonl","".join(json.dumps(r,ensure_ascii=False)+"\n" for r in rows))
    return rows


if __name__=="__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--live",action="store_true")
    rows = prepare()
    if cli.parse_args().live:
        os.environ.update(LLM_TEMPERATURE="0",LLM_INCLUDE_USAGE="1",LLM_MAX_RETRIES="0",LLM_RETRIES="0")
        with ProcessPoolExecutor(max_workers=6) as pool:
            list(pool.map(pair,rows))
        if any(not (OUT/f"{r['id']}-{arm}.json").exists() for r in rows for arm in ("basic","scoped")):
            raise RuntimeError("Incomplete trial")
