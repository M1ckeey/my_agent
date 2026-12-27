"""Verify every answer independently from the actual material visible to the agent."""
from collections import Counter
from fractions import Fraction
import re
import unittest

from eval.audit100_data import ROOT, KINDS, DOMAINS
from eval.audit100_run import dataset, check


def reconstruct(case):
    keys = re.search(r"仅考虑批次 ([K\d,]+)",case["query"])[1].split(",")
    # value, sample size, latency, evidence ID
    left, right, versions = {},{},{}
    for note in case["notes"]:
        txt = note["content"]
        key = re.search(r"批次 (K\d+)",txt)[1]
        if key in keys:
            left[key] = (Fraction(re.search(r"正式值 ([\d.]+)",txt)[1]),
                         int(re.search(r"有效样本数 (\d+)",txt)[1]),
                         int(re.search(r"推理延迟 (\d+)",txt)[1]),re.search(r"REP-\d+",txt)[0])
    for line,txt in enumerate((ROOT/case["path"]).read_text(encoding="utf8").splitlines()[2:],3):
        key,rev,status,protocol,size,cost,value = txt.split()
        if key in keys and status=="有效" and protocol=="P1" and int(rev)>versions.get(key,-1):
            versions[key] = int(rev)
            right[key] = (Fraction(value),int(size),int(cost),line)
    kind = case["kind"]
    keys = [k for k in keys if k in right]
    xs = [left[k] for k in keys]
    ys = [right[k] for k in keys]

    def select(data):
        if kind=="budget":
            limit = int(re.search(r"延迟≤(\d+)",case["query"])[1])
            winner = sorted((k for k in keys if data[k][2]<=limit),key=lambda k:(-data[k][0],k))[0]
            return [data[winner]]
        if kind=="trim":
            return [data[k] for k in sorted(keys,key=lambda k:(data[k][0],k))[1:-1]]
        return [data[k] for k in keys]

    def summarize(items):
        values = [row[0] for row in items]
        if kind=="weighted":
            return sum(v*n for v,n,_,_ in items)/sum(t[1] for t in items)
        if kind=="revision":
            return sum(sorted(values)[1:3])/2
        if kind=="relative":
            return sum(100*(v-values[0])/values[0] for v in values[1:])/3
        if kind=="interaction":
            return sum(s*v for s,v in zip([1,-1,-1,1],values))
        if kind=="transfer":
            return 100*(values[3]+values[2])/(values[1]+values[0])
        if kind=="harmonic":
            return 4/sum(1/v for v in values)
        return sum(values)/len(values)

    xs,ys = select(left),select(right)
    if kind=="paired":
        delta = sum(sorted(x[0]-y[0] for x,y in zip(xs,ys))[1:3])/2
    elif kind=="protocol" and len(xs)<3:
        delta = None
    else:
        delta = summarize(xs)-summarize(ys)
    return dict(result="incomparable" if delta is None else "equal" if delta==0 else
                "higher" if delta>0 else "lower",
                reports=sorted(x[3] for x in xs),lines=sorted(x[3] for x in ys),
                delta=float(delta) if delta is not None else None)


class AuditTest(unittest.TestCase):
    def test_answer_keys(self):
        cases = dataset()
        test = [c for c in cases if c["split"]=="test"]
        self.assertEqual(Counter(c["kind"] for c in test),dict.fromkeys(KINDS,10))
        self.assertEqual(Counter(c["domain"] for c in test),dict.fromkeys(DOMAINS,20))
        for case in cases:
            with self.subTest(case=case["id"]):
                expected = reconstruct(case)
                gold = case["gold"]
                for field in ("reports","lines","result"):
                    self.assertEqual(expected[field],gold[field])
                if expected["delta"] is not None:
                    self.assertAlmostEqual(expected["delta"],gold["delta"],places=9)
                else:
                    self.assertIsNone(gold["delta"])

    def test_numeric_and_format(self):
        gold = dict(result="higher",delta=1.5,lines=[1],reports=["X"])
        answer = '{"result":"higher","delta":1.501,"lines":[1],"reports":["X"]}'
        self.assertTrue(all(check(answer,gold).values()))
        for wrong in ("1.502","true","null",'"1.5"'):
            self.assertFalse(check(answer.replace("1.501",wrong),gold)["numeric"])
        self.assertFalse(all(check("not JSON",gold).values()))
