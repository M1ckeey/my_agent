"""Compute auditable LLM estimates from immutable rate snapshots and call logs."""
import argparse
from collections import Counter
from decimal import Decimal
import json
from pathlib import Path


def load_rates(path):
    data = json.loads(Path(path).read_text(encoding='utf-8-sig'))
    if not data.get('currency') or not data.get('as_of') or not data.get('source'):
        raise ValueError('Rates require currency, as_of and source')
    for rate in data['models'].values():
        for key in ('input_per_million', 'output_per_million'):
            value = Decimal(str(rate[key]))
            if not value.is_finite() or value < 0:
                raise ValueError('Rates must be finite and non-negative')
    return data


def calculate(events, rates):
    amount = Decimal(0)
    missing = Counter()
    priced = 0
    for event in events:
        rate = rates['models'].get(event.get('model'))
        if event.get('status') != 'success':
            missing['failed_call_unknown_usage'] += 1
            continue
        if rate is None:
            missing['model_price_missing'] += 1
            continue
        inp, out = event.get('input_tokens'), event.get('output_tokens')
        if any(type(x) is not int or x < 0 for x in (inp, out)):
            missing['usage_missing'] += 1
            continue
        # Flat rates explicitly apply to all input tokens. Cache-sensitive rates
        # require a cache count; absence is unknown, never assumed zero.
        cache = event.get('cached_input_tokens')
        if 'cached_input_per_million' in rate:
            if type(cache) is not int or not 0 <= cache <= inp:
                missing['cached_usage_missing'] += 1
                continue
            cache_rate = Decimal(str(rate['cached_input_per_million']))
            if not cache_rate.is_finite() or cache_rate < 0:
                raise ValueError('Invalid cached input rate')
            input_cost = Decimal(inp-cache)*Decimal(str(rate['input_per_million'])) + Decimal(cache)*cache_rate
        else:
            input_cost = Decimal(inp)*Decimal(str(rate['input_per_million']))
        amount += (input_cost + Decimal(out)*Decimal(str(rate['output_per_million']))) / Decimal(1000000)
        priced += 1
    complete = bool(events) and not missing
    return {'status': 'measured' if complete else 'partial' if priced else 'unavailable',
            'value': float(amount) if complete else None, 'amount': float(amount) if complete else None,
            'known_amount': float(amount), 'currency': rates['currency'],
            'priced_calls': priced, 'observed_calls': len(events), 'missing_reasons': dict(missing),
            'reason': 'LLM estimate for observed calls only; excludes search charges and invisible SDK retries.'}


def summarize(run, rates_path=None):
    snapshot = run/'pricing.snapshot.json'
    if snapshot.exists():
        rates = load_rates(snapshot)
        if rates_path and load_rates(rates_path) != rates:
            raise ValueError('Existing price snapshot differs; do not overwrite historical prices')
    elif rates_path:
        rates = load_rates(rates_path)
        snapshot.write_text(json.dumps(rates,ensure_ascii=False,indent=2),encoding='utf-8')
    else:
        raise ValueError('Provide --prices for the first calculation')
    by_task, all_events = {}, []
    for path in sorted((run/'logs').glob('*.jsonl')):
        events=[json.loads(s) for s in path.read_text(encoding='utf-8').splitlines() if s.strip()]
        all_events.extend(events)
        task=path.stem.rsplit('_',1)[0]
        by_task.setdefault(task,[]).extend(events)
    result={'scope':'all_logged_attempts', 'pricing':rates, 'total':calculate(all_events,rates),
            'per_question':{k:calculate(v,rates) for k,v in by_task.items()}}
    (run/'costs.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--run-dir',type=Path,required=True)
    p.add_argument('--prices',type=Path)
    a=p.parse_args()
    print(json.dumps(summarize(a.run_dir,a.prices)['total'],ensure_ascii=False,indent=2))

if __name__=='__main__':
    main()
