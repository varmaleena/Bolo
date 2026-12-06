"""Report paired observed labor and costs. Never substitute workflow wall time for labor."""
import argparse
import csv
import json
import math
from collections import defaultdict
from pathlib import Path


def summarize(rows, hourly_labor_inr):
    if not math.isfinite(hourly_labor_inr) or hourly_labor_inr <= 0:
        raise ValueError('A positive observed labor rate is required')
    pairs = defaultdict(dict)
    counts = defaultdict(lambda: {'attempts':0,'successful':0})
    for row in rows:
        mode = row['mode']
        if mode not in {'manual','bolo'}: raise ValueError('mode must be manual or bolo')
        seconds = float(row['active_seconds'])
        if not math.isfinite(seconds) or seconds < 0: raise ValueError('Invalid active_seconds')
        success = row['success'].strip().lower()
        if success not in {'true','false'}: raise ValueError('success must be true or false')
        counts[mode]['attempts'] += 1
        counts[mode]['successful'] += success == 'true'
        key = (row['pair_id'], row['language'], row['environment'])
        if mode in pairs[key]: raise ValueError('Duplicate mode in a matched trial pair')
        cost = float(row['cost_inr']) if row.get('cost_inr','').strip() else None
        if cost is not None and (not math.isfinite(cost) or cost < 0): raise ValueError('Invalid attributed cost')
        pairs[key][mode] = {'seconds':seconds,'success':success=='true','cost':cost}
    matched = [pair for pair in pairs.values() if len(pair)==2 and all(p['success'] for p in pair.values())]
    savings = [(p['manual']['seconds']-p['bolo']['seconds']) for p in matched]
    priced = [p for p in matched if all(p[m]['cost'] is not None for m in ('manual','bolo'))]
    net = [(p['manual']['seconds']-p['bolo']['seconds'])/3600*hourly_labor_inr + p['manual']['cost']-p['bolo']['cost'] for p in priced]
    return {'source':'observed paired trials; user-supplied cost attribution, not provider billing verification',
        'attempts':dict(counts),'matched_successful_pairs':len(matched),'unmatched_or_unsuccessful_pairs':len(pairs)-len(matched),
        'mean_active_seconds_saved':sum(savings)/len(savings) if savings else None,
        'fully_priced_pairs':len(priced),'mean_net_saving_inr':sum(net)/len(net) if net else None,
        'labor_rate_inr_per_hour':hourly_labor_inr,
        'limitations':'Report failed attempts separately; successful-pair savings alone are not an overall ROI claim. Include human review, retries, model, compute and storage costs. No extrapolation or error-avoidance claim is generated.'}


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('observations',type=Path)
    parser.add_argument('--hourly-labor-inr',type=float,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    with args.observations.open(encoding='utf-8',newline='') as stream:
        report=summarize(list(csv.DictReader(stream)),args.hourly_labor_inr)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(f'Wrote measured report: {args.output}')
