"""Aggregate reported token usage; never substitute unknown usage with zero."""
import argparse
import json
from pathlib import Path


def aggregate(events):
    known = {'input_tokens': 0, 'output_tokens': 0, 'cached_input_tokens': 0, 'total_tokens': 0}
    counts = dict.fromkeys(known, 0)
    failed = 0
    derived = 0
    for event in events:
        if event.get('status') != 'success':
            failed += 1
            continue
        values = {key: event.get(key) for key in known}
        valid = lambda x: type(x) is int and x >= 0
        if not valid(values['total_tokens']) and valid(values['input_tokens']) and valid(values['output_tokens']):
            values['total_tokens'] = values['input_tokens'] + values['output_tokens']
            derived += 1
        for key, value in values.items():
            if valid(value):
                known[key] += value
                counts[key] += 1
    complete = bool(events) and not failed and all(counts[key] == len(events) for key in ('input_tokens','output_tokens','total_tokens'))
    return {'status': 'measured' if complete else 'partial' if any(counts.values()) else 'unavailable',
            'value': known['total_tokens'] if complete else None,
            'unit': 'tokens', 'known_tokens': known, 'reported_calls': counts,
            'observed_calls': len(events), 'failed_calls': failed,
            'derived_total_calls': derived,
            'reason': '仅统计已记录调用；缓存输入属于输入子集，不重复相加。失败或缺失用量不按零计算；SDK 内部重试不可见。'}


def summarize(run):
    groups = {}
    all_events = []
    for path in sorted((run/'logs').glob('*.jsonl')):
        events = [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()]
        task = path.stem.rsplit('_', 1)[0]
        groups.setdefault(task, []).extend(events)
        all_events.extend(events)
    result = {'scope': 'all_logged_attempts', 'total': aggregate(all_events),
              'per_question': {key: aggregate(events) for key, events in groups.items()}}
    (run/'tokens.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    return result

if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-dir', type=Path, required=True)
    args=parser.parse_args()
    print(json.dumps(summarize(args.run_dir)['total'],ensure_ascii=False,indent=2))
