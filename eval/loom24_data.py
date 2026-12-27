"""Deterministic, entirely synthetic paired research benchmark."""
import json
from pathlib import Path
from random import Random

ROOT = Path(__file__).resolve().parents[1]
DIR = ROOT/"eval/fixtures/loom24"
RULES = """仅依据实验笔记和指定文件，使用 read_file 核验论文行号。SPL 越高越好。严格返回一个 JSON 对象，无解释。
格式 {"result":"higher|lower|equal|incomparable","delta":有符号数或null,"reports":["实验报告编号"],"lines":[论文证据行号整数]}。
比较实验减论文（百分点，最多两位小数），result 表示实验相对论文的方向。不可比时 delta=null。列出所有且仅参与判断的实验报告编号及论文数据行，包括不可比时的候选行；排除其他行和表头。"""


def build(seed=240731):
    rng = Random(seed)
    notes, cases = [], []
    splits = ["R2R","RxR","REVERIE","R4R"]
    for i in range(32):
        dataset = splits[i%4]
        value = rng.randint(400,700)
        code = f"V{rng.randrange(100000,999999)}"
        name = f"实验 N{i+1:02}"
        budget = rng.choice([12,16,20,24])
        content = (f"{name}，正式报告编号 {code}，{dataset} 的 unseen 验证集。"
                   f"正式 SPL {value/10:.1f}%，SR {(value+92)/10:.1f}%，最大步数 {budget}。"
                   f"使用随机种子 {rng.randrange(1000,9000)}，在第 {rng.randrange(12,55)} 轮冻结权重。"
                   f"先导试验 SPL {(value-17)/10:.1f}%，不得并入正式结果。"
                   f"路径回放窗口为 {rng.choice([3,6,9])}，文本编码器学习率为 {rng.choice([1,3,5])}e-5。"
                   "采样单位为独立路径，包含未到达终点的轨迹；各项指标均按百分制记录。"
                   "复现时保持验证划分、停止策略与正式配置一致。")
        notes.append(dict(title=name,summary=f"{dataset} unseen，正式验证",content=content,
                          kind="note",code=code,value=value,budget=budget,dataset=dataset))
    assert len(set(n["code"] for n in notes))==len(notes)
    indices = rng.sample(range(32),26)
    for i,k in enumerate(indices):
        n = notes[k]
        ds, v, budget = n["dataset"], n["value"], n["budget"]
        pair = notes[(k+4)%32]
        kind = ("single","mean","filter","protocol")[i%4]
        name = f"Q{i+1:02}"
        path = f"eval/fixtures/loom24/{name}.txt"
        report_ids = [n["code"]]
        who = n["title"]
        ref = v + rng.choice([-35,-14,-6,5,17,24])
        value = v/10
        mismatch = False
        rows = [("main","unseen",budget,ref),("main","seen",budget,ref+30),
                ("ablation","unseen",budget,ref-10),("main","test",budget,ref+5)]
        target = [0]
        if kind=="single":
            task = "对照同一数据集的 main、unseen 行。仅按数据集与划分对齐。"
            if i==8:
                rows[0] = ("main","unseen",budget,v)
        elif kind=="mean":
            who += " 和 "+pair["title"]
            report_ids.append(pair["code"])
            value = (v+pair["value"])/20
            rows.append(("main","unseen",budget,ref+9))
            target.append(4)
            task = "实验侧取两项正式 SPL 的算术平均；论文侧取全部 main、unseen 行的算术平均。仅按数据集和划分对齐，不要求步数一致。"
        elif kind=="filter":
            rows.append(("main","unseen",budget+4,ref+23))
            task = "只取 main、unseen 且最大步数与实验完全相同的行。"
        else:
            mismatch = i in (3,15,23)
            rows[0] = ("main","unseen",budget+4 if mismatch else budget,ref)
            task = "检查唯一的 main、unseen 行。最大步数不一致则不可比，仍须引用该行；一致则比较 SPL。"
        order = list(range(len(rows)))
        rng.shuffle(order)
        text = [f"模拟论文 {name} | {ds} | 结果为百分数，步数是推理上限",
                "模型 | 划分 | 最大步数 | SR | SPL"]
        for idx in order:
            method,split,b,score = rows[idx]
            text.append(f"{method} | {split} | {b} | {(score+85)/10:.1f} | {score/10:.1f}")
        delta = round(value-sum(rows[t][3] for t in target)/(10*len(target)),2)
        gold = dict(result="incomparable" if mismatch else "higher" if delta>0 else "lower" if delta<0 else "equal",
                    delta=None if mismatch else delta,reports=report_ids,
                    lines=sorted(order.index(t)+3 for t in target))
        cases.append(dict(id=name,kind=kind,split="pilot" if i>=24 else "test",path=path,
                          query=f"对比{who}的正式 SPL 与论文 {path}。{task}\n{RULES}",
                          gold=gold,excerpt="\n".join(text)+"\n"))
    if seed!=240731:
        cases = cases[:12]
        for i,c in enumerate(cases):
            new_id = f"H{i+1:02}"
            for field in ("path","query","excerpt"):
                c[field] = c[field].replace(c["id"],new_id)
            c["id"] = new_id
            c["split"] = "holdout"
    return notes,cases


def freeze(seed,prefix):
    DIR.mkdir(exist_ok=True,parents=True)
    notes,cases = build(seed)
    for row in cases:
        (ROOT/row["path"]).write_text(row.pop("excerpt"),encoding="utf8")
    for name,rows in [("notes",notes),("tasks",cases)]:
        (DIR/f"{prefix}{name}.jsonl").write_text("".join(json.dumps(r,ensure_ascii=False)+"\n" for r in rows),encoding="utf8")

if __name__=="__main__":
    freeze(240731,"")
    freeze(919241,"holdout-")
