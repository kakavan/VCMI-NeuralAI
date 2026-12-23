#!/usr/bin/env python3
"""Step 3b: compare selectors on the same verified table. No battles, no model calls."""
import argparse
from pathlib import Path
import numpy as np

import common as C
from common import require


def forecast_choice(position):
    f = lambda a: position['actions'][str(a)]['features']
    return max(position['alternatives'], key=lambda a: (f(a)['pred_enemy_loss'], -f(a)['pred_own_loss'], -a))


def score(position, outcomes, action):
    """One choice against the recorded baseline and against the best alternative of the menu."""
    base = outcomes[str(position['baseline'])]
    best = base
    for a in position['alternatives']:
        o = outcomes[str(a)]
        if C.better((o['enemy'], o['own']), (best['enemy'], best['own'])):
            best = o
    if action is None:  # no valid answer: the baseline stays, nothing is gained
        o, seconds = base, 0.
    else:
        o, seconds = outcomes[str(action)], outcomes[str(action)]['seconds']
    return {'improved': float(C.better((o['enemy'], o['own']), (base['enemy'], base['own']))),
            'gain': o['enemy'] - base['enemy'], 'own_change': o['own'] - base['own'],
            'regret': best['enemy'] - o['enemy'],
            'hit_best': float((o['enemy'], o['own']) == (best['enemy'], best['own'])), 'engine_seconds': seconds}


def complete(position, table):
    return all(v is not None for v in table[position['id']].values())


def evaluate(positions, table, choose, costs=None):
    """choose(position) returns a list of equally likely actions (one element if deterministic)."""
    groups, rows, qwen_seconds, qwen_cpu, invalid = {}, [], 0., 0., 0
    for p in positions:
        record = (costs or {}).get(p['id'], {})
        qwen_seconds += record.get('seconds', 0.)
        qwen_cpu += record.get('cpu_seconds') or 0.
        options = choose(p)
        invalid += options == [None]
        scores = [score(p, table[p['id']], a) for a in options]
        row = {k: float(np.mean([s[k] for s in scores])) for k in scores[0]}
        rows.append(row)
        groups.setdefault(p['battle'], []).append(row['gain'])
    mean = {k: float(np.mean([r[k] for r in rows])) for k in rows[0] if k != 'engine_seconds'}
    _, ci = C.interval(groups)
    improvements = sum(r['improved'] for r in rows)
    engine_seconds = sum(r['engine_seconds'] for r in rows)
    hours = (qwen_seconds + engine_seconds) / 3600
    return {'positions': len(rows), **mean, 'gain_ci95': ci, 'improvements': improvements, 'invalid': invalid,
            'model_seconds': qwen_seconds, 'model_cpu_seconds': qwen_cpu, 'engine_seconds': engine_seconds,
            'improvements_per_hour': improvements / hours if hours else None}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root', type=Path, required=True)
    p.add_argument('--run', required=True)
    a = p.parse_args()
    out = C.out_dir(a.root, a.run)
    positions = C.load(out / 'positions.json')
    table = C.load(out / 'table.json')
    used = [x for x in positions if complete(x, table)]
    require(used, 'no complete positions')
    selectors = {'random': (lambda x: x['alternatives'], None),
                 'forecast': (lambda x: [forecast_choice(x)], None)}
    for path in sorted(out.glob('select-*.json')):
        choices = C.load(path)['choices']
        require(all(x['id'] in choices for x in used), f'{path.name} is unfinished')
        selectors[path.stem[7:]] = ((lambda c: lambda x: [c[x['id']]['action']])(choices), choices)
    report = {'positions': len(positions), 'complete': len(used),
              'note': 'gain/regret are enemy loss in percentage points; one continuation seed per position',
              'splits': {}}
    for split in ('all', 'train', 'test'):
        subset = [x for x in used if split == 'all' or x['split'] == split]
        report['splits'][split] = {n: evaluate(subset, table, f, c) for n, (f, c) in selectors.items()} if subset else {}
    C.dump(out / 'compare.json', report)
    print(f"{'selector':<14}{'improved':>9}{'gain pp':>9}{'regret':>8}{'best':>6}{'per hour':>10}")
    for name, r in report['splits']['all'].items():
        rate = '-' if r['improvements_per_hour'] is None else f"{r['improvements_per_hour']:.1f}"
        print(f"{name:<14}{r['improved']:>9.2f}{r['gain']:>9.2f}{r['regret']:>8.2f}{r['hit_best']:>6.2f}{rate:>10}")
    print('REPORT', out / 'compare.json')


if __name__ == '__main__':
    main()
