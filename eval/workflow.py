"""Offline review packets, readable summaries and guarded run comparison."""
import argparse
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def prepare(run):
    rows = [json.loads(s) for s in (HERE / "dataset.jsonl").read_text(encoding="utf-8").splitlines() if s.strip()]
    meta = read(HERE / "dataset-meta.json")
    if read(run / "manifest.json")["dataset_version"] != meta["version"]:
        raise ValueError("Dataset version mismatch")
    folder = run / "review_drafts"
    folder.mkdir(exist_ok=True)
    for row in rows:
        source = run / "raw" / (row["id"] + ".json")
        if not source.exists():
            continue
        raw = read(source)
        citations = [c for c in raw.get("citations", []) if c.get("type") == "citation"]
        draft = folder / (row["id"] + ".json")
        if not draft.exists():
            draft.write_text(json.dumps({
                "reviewer": "", "raw_sha256": fingerprint(raw),
                "annotation_status": row.get("annotation_status"),
                "expected_subquestions": row.get("expected_subquestions", []),
                "coverage_checks": [None for _ in row.get("expected_subquestions", [])],
                "citation_checks": [{"source": c.get("source"), "exists": None, "faithful": None, "reason": ""} for c in citations],
                "notes": "Fill all decisions with true/false and reviewer; copy to review/<id>.json only after review."
            }, ensure_ascii=False, indent=2), encoding="utf-8")
        packet = folder / (row["id"] + ".md")
        packet.write_text("# " + row["topic"] + "\n\n" + raw.get("report", "") + "\n\n## Evidence and citation records\n\n```json\n" + json.dumps({"citations": citations, "findings": raw.get("raw_findings") or raw.get("findings", [])}, ensure_ascii=False, indent=2) + "\n```\n", encoding="utf-8")


def render(run):
    summary = read(run / "summary.json")
    lines = ["# 评测结果", "", "流程完成不代表研究质量合格；null 表示未测出。", "", f"题集：{summary['dataset_version']}；指标：{summary['metric_version']}", "", "| 指标 | 状态 | 值 | 原因 |", "|---|---|---|---|"]
    for name, item in summary["seven_metrics"].items():
        reason = str(item.get("reason", "")).replace("|", "/").replace("\n", " ")
        lines.append(f"| {name} | {item['status']} | {item.get('value')} | {reason} |")
    lines += ["", "## 逐题运行", "", "| ID | 状态 | 耗时（秒） |", "|---|---|---|"]
    for item in summary["per_question"]:
        lines.append(f"| {item['id']} | {item['status']} | {item.get('elapsed_seconds')} |")
    (run / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def compare(before, after):
    a, b = read(before / "summary.json"), read(after / "summary.json")
    for key in ("dataset_version", "metric_version"):
        if a[key] != b[key]:
            raise ValueError(f"Cannot compare different {key}")
    if {q['id'] for q in a['per_question']} != {q['id'] for q in b['per_question']}:
        raise ValueError("Task IDs differ")
    result = {"before": str(before), "after": str(after), "warning": "Descriptive comparison only; inspect configuration and human review differences. No significance claim.", "metrics": {}}
    for name, newer in b['seven_metrics'].items():
        older = a['seven_metrics'][name]
        valid = all(x.get('status') == 'measured' and type(x.get('value')) in (int, float) for x in (older, newer))
        result['metrics'][name] = {"before": older, "after": newer, "delta": newer['value'] - older['value'] if valid else None}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['prepare', 'render', 'compare'])
    parser.add_argument('--run-dir', type=Path, required=True)
    parser.add_argument('--baseline', type=Path)
    args = parser.parse_args()
    if args.action == 'prepare':
        prepare(args.run_dir)
    elif args.action == 'render':
        render(args.run_dir)
    else:
        if args.baseline is None:
            parser.error('--baseline is required for compare')
        result = compare(args.baseline, args.run_dir)
        (args.run_dir / 'comparison.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
