"""Synthetic research audit benchmark. Freeze these inputs before inference."""
from pathlib import Path
from random import Random
from statistics import mean, median
import json

ROOT = Path(__file__).resolve().parents[1]
DIR = ROOT/"eval/fixtures/audit100"
KINDS = ["weighted","revision","paired","interaction","budget","relative","trim","protocol","transfer","harmonic"]
DOMAINS = ["导航 SPL","图文检索 Recall@5","分割 mIoU","文档问答 ANLS","语音识别准确率"]
RULES = """全部得分为百分制，越高越好。用 read_file 核验指定论文；只用笔记正文的正式值，忽略初测。按题意分别得到实验、论文统计量，delta=实验统计量减论文统计量，勿中间舍入，最终保留至少三位小数（绝对误差≤0.001）。正数 higher，负数 lower，零 equal，无法比较则 incomparable 且 delta=null。
只返回 JSON {"result":"方向","delta":数值或null,"reports":["正式报告编号"],"lines":[论文实际行号整数]}。仅列最终使用的实验报告编号、论文数据行，各一次，不含表头。证据范围按题目具体要求。"""


def generate(i):
    rng = Random(734200+i)
    kind = KINDS[i%10]
    domain = DOMAINS[(i//10+i%10)%5]
    uid = f"A{i+1:03}"
    path = f"eval/fixtures/audit100/{uid}.txt"
    tags = rng.sample(range(10,99),20)
    ids = rng.sample(range(100000,999999),20)
    notes, rows = [], []
    for j in range(20):
        k = f"K{tags[j]}"
        val = rng.randint(420,860)/10
        code = f"REP-{ids[j]}"
        size = rng.randint(31,235)
        cost = rng.randrange(10,50)
        notes.append(dict(title=f"{k} 实验",summary=f"{domain}，验证集，批次 {k}",kind="note",
            content=f"批次 {k}，正式报告编号 {code}。{domain} 初测 {val-1.7:.1f}，正式值 {val}。"
                    f"有效样本数 {size}，推理延迟 {cost} ms。独立评测，正式版本用固定阈值，保留所有失败案例。"
                    f"随机种子 {rng.randrange(1000,9999)}，复现时使用冻结权重。"))
        if j<6:
            rows.append(dict(key=k,code=code,x=val,n=size,c=cost,
                             y=rng.randint(420,860)/10,m=rng.randint(31,235),d=rng.randrange(10,50),
                             version=2,status="有效",protocol="P1"))
    chosen = rows[:4]
    keys = [r["key"] for r in chosen]
    a,b,c,d = keys
    left = right = chosen
    x,y = ([r[k] for r in chosen] for k in ("x","y"))
    if kind=="weighted":
        task = "四批分别用实验侧和论文侧各自有效样本数加权，比较两个加权均值。"
        def weighted(v,w):
            return sum(r[v]*r[w] for r in chosen)/sum(r[w] for r in chosen)
        delta = weighted("x","n")-weighted("y","m")
    elif kind=="revision":
        task = "逐批次取论文中版本号最大的有效行，撤回行不可用。实验与论文分别算四批中位数，证据列出全部四批有效输入。"
        for j,r in enumerate(chosen):
            rows.append(dict(r,version=1,y=r["y"]-2))
            rows.append(dict(r,version=3,status="撤回",y=r["y"]+1))
            if j%2:
                r["version"]=4
        delta = median(x)-median(y)
    elif kind=="paired":
        task = "按批次对齐，先算各批实验减论文，再取四个差的中位数（不是两侧中位数相减）。证据列全四对。"
        delta = median(u-v for u,v in zip(x,y))
    elif kind=="interaction":
        task = f"两侧分别计算双重差分 ({d}−{c})−({b}−{a})，再相减。"
        delta = (x[3]-x[2])-(x[1]-x[0])-((y[3]-y[2])-(y[1]-y[0]))
    elif kind=="budget":
        cap = max(26,min(r["c"] for r in chosen),min(r["d"] for r in chosen))
        task = f"在各侧独立筛选延迟≤{cap} ms的批次，再分别取最高分。并列按批次名升序选首个。仅引用各自胜者，允许两侧批次不同。"
        def winner(v,t):
            return min((r for r in chosen if r[t]<=cap),key=lambda r:(-r[v],r["key"]))
        left,right = [winner("x","c")],[winner("y","d")]
        delta = left[0]["x"]-right[0]["y"]
    elif kind=="relative":
        task = f"{a} 是基线。分别计算其余三批均值相对本侧基线的涨幅 (均值/基线−1)×100，再比较涨幅差（百分点）。"
        delta = 100*(mean(x[1:])/x[0]-mean(y[1:])/y[0])
    elif kind=="trim":
        task = "两侧各自按分数去掉一个最高和一个最低，取剩余两批均值。分数并列时按批次名升序排序后去首尾。仅引用两侧各自保留的两批。"
        left,right = [sorted(chosen,key=lambda r:(r[v],r["key"]))[1:-1] for v in ("x","y")]
        delta = mean(r["x"] for r in left)-mean(r["y"] for r in right)
    elif kind=="protocol":
        task = "仅使用论文协议 P1 且未撤回的对应批次做配对平均。少于3对不可比。不论是否足够均只引用符合要求的全部配对。"
        order = rng.sample(chosen,4)
        count = 2 if (i//10)%2 else 3
        order[-1]["protocol"]="P2"
        if count==2:
            order[-2]["status"]="撤回"
        left = right = order[:count]
        delta = None if count<3 else mean(r["x"]-r["y"] for r in left)
    elif kind=="transfer":
        task = f"每侧先计算源域均值 ({a},{b}) 和目标域均值 ({c},{d})，再算保留率=目标均值/源均值×100，比较保留率差。"
        delta = 100*(sum(x[2:])/sum(x[:2])-sum(y[2:])/sum(y[:2]))
    else:
        task = "每侧求四批调和均值 4 / sum(1/得分)，再相减。"
        delta = 4/sum(1/v for v in x)-4/sum(1/v for v in y)
    rng.shuffle(rows)
    rng.shuffle(notes)
    lines = [f"模拟论文 {uid} | {domain} | 验证集","批次 版本 状态 协议 有效样本数 延迟(ms) 得分"]
    for j,r in enumerate(rows,3):
        r["line"]=j
        lines.append("{key} {version} {status} {protocol} {m} {d} {y:.1f}".format(**r))
    result = "incomparable" if delta is None else "equal" if abs(delta)<1e-9 else "higher" if delta>0 else "lower"
    gold = dict(delta=delta,result=result,reports=sorted(r["code"] for r in left),lines=sorted(r["line"] for r in right))
    query = f"核查{domain}，仅考虑批次 {','.join(keys)}。论文文件 {path}。{task}\n{RULES}"
    return dict(id=uid,kind=kind,domain=domain,path=path,query=query,gold=gold,notes=notes,
                excerpt="\n".join(lines)+"\n",split="test" if i<100 else "pilot")


def freeze():
    DIR.mkdir(exist_ok=True,parents=True)
    cases = [generate(i) for i in range(102)]
    for r in cases:
        (ROOT/r["path"]).write_text(r.pop("excerpt"),encoding="utf8")
    (DIR/"dataset.jsonl").write_text("".join(json.dumps(r,ensure_ascii=False)+"\n" for r in cases),encoding="utf8")


if __name__=="__main__":
    freeze()
