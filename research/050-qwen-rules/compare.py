#!/usr/bin/env python3
"""Step 3b: choose, then judge every choice on the eval seeds. No battles, no model calls."""
import argparse
from pathlib import Path
import numpy as np

import common as C
import outcomes as O
from common import require


def forecast_choice(position):
    f = lambda a: position['actions'][str(a)]['features']
    return max(position['alternatives'], key=lambda a: (f(a)['pred_enemy_loss'], -f(a)['pred_own_loss'], -a))


def search_choice(position, entry):
    """Best action on the select seeds: what brute-force search would pick."""
    return O.best(entry, 'select', position['alternatives'], position['baseline'])


def score(position, entry, action, block):
    """One choice against the recorded action on the same seeds."""
    base = position['baseline']
    if action is None:  # no valid answer: the recorded action stays
        action = base
    s = O.paired(entry, block, action, base)
    return {'improved': float(C.better(O.mean(entry, block, action), O.mean(entry, block, base))),
            'gain': s['gain'], 'own_change': s['own_change'], 'win_change': s['win_change'],
            'stable_better': float(s['verdict'] == 'positive'), 'stable_worse': float(s['verdict'] == 'negative'),
            'better_share': s['better_share'], 'worse_share': s['worse_share']}


def usable(position, table):
    return all(O.complete(table[position['id']], b) for b in O.BLOCKS)


def evaluate(positions, table, choose, costs=None, block='eval', search_cost=False):
    """choose(position, entry) returns equally likely actions (one element if deterministic)."""
    groups, rows, model_seconds, model_cpu, engine_seconds, invalid = {}, [], 0., 0., 0., 0
    for p in positions:
        entry = table[p['id']]
        record = (costs or {}).get(p['id'], {})
        model_seconds += record.get('seconds', 0.)
        model_cpu += record.get('cpu_seconds') or 0.
        if search_cost:  # finding the action took every select battle of this position
            engine_seconds += sum(r['seconds'] for a in entry['actions'].values() for r in a['select'] if r)
        options = choose(p, entry)
        invalid += options == [None]
        scores = [score(p, entry, a, block) for a in options]
        row = {k: float(np.mean([s[k] for s in scores])) for k in scores[0]}
        rows.append(row)
        groups.setdefault(p['seed'], []).append(row['gain'])  # one source battle, one cluster
    mean = {k: float(np.mean([r[k] for r in rows])) for k in rows[0]}
    _, ci = C.interval(groups)
    stable = sum(r['stable_better'] for r in rows)
    hours = (model_seconds + engine_seconds) / 3600
    return {'positions': len(rows), **mean, 'gain_ci95': ci, 'stable_improvements': stable, 'invalid': invalid,
            'model_seconds': model_seconds, 'model_cpu_seconds': model_cpu,
            'search_engine_worker_seconds': engine_seconds,
            'stable_improvements_per_hour': stable / hours if hours else None}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root', type=Path, required=True)
    p.add_argument('--run', required=True)
    a = p.parse_args()
    out = C.out_dir(a.root, a.run)
    positions = C.load(out / 'positions.json')
    table = C.load(out / 'table.json')
    used = [x for x in positions if x['id'] in table and usable(x, table)]
    require(used, 'no usable positions')
    selectors = {'random': (lambda x, e: x['alternatives'], None, False),
                 'forecast': (lambda x, e: [forecast_choice(x)], None, False),
                 'search': (lambda x, e: [search_choice(x, e)], None, True)}
    for path in sorted(out.glob('select-*.json')):
        choices = C.load(path)['choices']
        require(all(x['id'] in choices for x in used), f'{path.name} is unfinished')
        selectors[path.stem[7:]] = ((lambda c: lambda x, e: [c[x['id']]['action']])(choices), choices, False)
    report = {'positions': len(table), 'usable': len(used),
              'note': 'judged on eval seeds, paired with the recorded action; gain in enemy-loss points',
              'splits': {}}
    for split in ('all', 'train', 'test'):
        subset = [x for x in used if split == 'all' or x['split'] == split]
        report['splits'][split] = {
            n: evaluate(subset, table, f, c, search_cost=s) for n, (f, c, s) in selectors.items()} if subset else {}
    # How much the search looks better on the seeds it chose from: pure selection optimism.
    report['search_on_its_own_seeds'] = evaluate(used, table, selectors['search'][0], block='select')
    C.dump(out / 'compare.json', report)
    print(f"{'selector':<14}{'improved':>9}{'gain pp':>9}{'stable+':>8}{'stable-':>8}{'wins':>7}")
    rows = list(report['splits']['all'].items()) + [('search(own)', report['search_on_its_own_seeds'])]
    for name, r in rows:
        print(f"{name:<14}{r['improved']:>9.2f}{r['gain']:>9.2f}{r['stable_better']:>8.2f}"
              f"{r['stable_worse']:>8.2f}{r['win_change']:>+7.2f}")
    print('REPORT', out / 'compare.json')


if __name__ == '__main__':
    main()
