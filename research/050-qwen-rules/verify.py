#!/usr/bin/env python3
"""Step 2: play every menu alternative with the models that produced the position."""
import argparse
from pathlib import Path

import common as C
from common import require
from castle_replay003 import intervals, replay_action


def job_of(position, action, name):
    left, right = position['policies']
    reference = Path(position['battle']) / 'decisions.jsonl'
    return {'id': name, 'script': str(C.HERE.parent / '035-castle/castle_dual011.py'),
            'args': ['--seed', str(position['seed']), '--left', left, '--right', right,
                     '--reference', str(reference), '--turn', str(position['turn']), '--action', str(action),
                     '--model-a', position['models']['A'], '--model-b', position['models']['B']]}


def jobs_for(positions):
    """All alternatives plus one control per source battle that repeats the recorded choice."""
    jobs = [job_of(p, a, f"{p['id']}-a{a}") for p in positions for a in p['alternatives']]
    controls = {}
    for p in positions:
        controls.setdefault(p['battle'], p)
    jobs += [job_of(p, p['baseline'], f"control-{p['id']}") for p in controls.values()]
    return jobs


def outcome(position, baseline_rows, case, action):
    """Losses after the decision, or None if the branch hit the round limit."""
    meta = C.load(case / 'lifecycle.json')
    if meta['round_limit']:
        return None
    rows = C.rows_of(case / 'battle')
    turn = position['turn']
    require(len(rows) >= turn and rows[turn - 1]['chosen'] == action, 'branch not reached')
    for row in rows[:turn]:
        require(row['chosen'] == replay_action(row, baseline_rows, turn, action), 'branch prefix')
    final = C.load(case / 'battle/result.json')['final_values']
    z = intervals(rows, final, turn)
    own, enemy = z['terminal_loss_pct']
    return {'enemy': enemy, 'own': own, 'seconds': meta['seconds']}


def table_for(positions, battles):
    table = {}
    for p in positions:
        base_rows = C.rows_of(p['battle'])
        base_final = C.load(Path(p['battle']) / 'result.json')['final_values']
        own, enemy = intervals(base_rows, base_final, p['turn'])['terminal_loss_pct']
        entry = {str(p['baseline']): {'enemy': enemy, 'own': own, 'seconds': 0.}}
        for a in p['alternatives']:
            entry[str(a)] = outcome(p, base_rows, battles / f"{p['id']}-a{a}", a)
        control = battles / f"control-{p['id']}"
        if control.exists():
            z = outcome(p, base_rows, control, p['baseline'])
            require(z is not None and (z['enemy'], z['own']) == (enemy, own),
                    'control replay differs from the recording: ' + p['id'])
        table[p['id']] = entry
    return table


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root', type=Path, required=True)
    p.add_argument('--run', required=True)
    p.add_argument('--workers', type=int, default=8)
    a = p.parse_args()
    out = C.out_dir(a.root, a.run)
    positions = C.load(out / 'positions.json')
    for x in positions:
        for team, path in x['models'].items():
            require(C.T.digest(path) == x['model_sha256'][team], 'frozen continuation weights changed')
    from engine import Engine
    engine = Engine(a.root, out, a.workers)
    cost = engine.run(jobs_for(positions))
    if cost:
        history = C.load(out / 'engine-cost.json') if (out / 'engine-cost.json').exists() else []
        C.dump(out / 'engine-cost.json', history + [cost])
    table = table_for(positions, out / 'battles')
    C.dump(out / 'table.json', table)
    missing = sum(v is None for e in table.values() for v in e.values())
    print('TABLE', len(table), 'positions,', missing, 'round-limit branches ->', out / 'table.json')


if __name__ == '__main__':
    main()
