#!/usr/bin/env python3
"""Step 2: every menu action and the recorded one, on the same reseeded continuations.

Refuses to run until check_reseed.py has passed for this engine and battle script.
--plan only prints the number of battles.
"""
import argparse
from pathlib import Path

import common as C
import outcomes as O
from common import require
from castle_replay003 import intervals, replay_action

RECORDED_WORKER = C.HERE.parent / '035-castle/castle_dual011.py'
# Must live outside research/026, 033 and 035: a change there makes every recorded battle
# incompatible with this checkout (see positions.compatible).
RESEED_WORKER = C.HERE / 'castle_reseed.py'


def job_of(position, action, name, reseed=None, script=RECORDED_WORKER):
    left, right = position['policies']
    reference = Path(position['battle']) / 'decisions.jsonl'
    job = {'id': name, 'script': str(script),
           'args': ['--seed', str(position['seed']), '--left', left, '--right', right,
                    '--reference', str(reference), '--turn', str(position['turn']), '--action', str(action),
                    '--model-a', position['models']['A'], '--model-b', position['models']['B']]}
    if reseed is not None:
        job['env'] = {'CASTLE_RESEED': str(reseed), 'CASTLE_RESEED_TURN': str(position['turn'])}
    return job


def actions_of(position):
    return [position['baseline']] + position['alternatives']


def jobs_for(positions, count, script):
    """Reseeded runs, plus one untouched control per source battle."""
    jobs = [job_of(p, a, f"{p['id']}-a{a}-r{s}", s, script)
            for p in positions for block in O.BLOCKS for s in O.seeds(block, count) for a in actions_of(p)]
    controls = {}
    for p in positions:
        controls.setdefault(p['battle'], p)
    jobs += [job_of(p, p['baseline'], f"control-{p['id']}") for p in controls.values()]
    return jobs


def outcome(position, baseline_rows, case, action, reseed=None):
    """Losses after the decision, or None if the branch hit the round limit."""
    meta = C.load(case / 'lifecycle.json')
    if reseed is not None:
        # Without the worker's own receipt the run would silently repeat the recorded RNG.
        receipt = case / 'battle/reseed.json'
        require(receipt.is_file() and C.load(receipt) == {'seed': reseed, 'turn': position['turn']},
                'reseed was not applied: ' + case.name)
    if meta['round_limit']:
        return None
    rows = C.rows_of(case / 'battle')
    turn = position['turn']
    require(len(rows) >= turn and rows[turn - 1]['chosen'] == action, 'branch not reached')
    for row in rows[:turn]:
        require(row['chosen'] == replay_action(row, baseline_rows, turn, action), 'branch prefix')
    final = C.load(case / 'battle/result.json')['final_values']
    own, enemy = intervals(rows, final, turn)['terminal_loss_pct']
    return {'enemy': enemy, 'own': own, 'seconds': meta['seconds']}


def recorded(position):
    rows = C.rows_of(position['battle'])
    final = C.load(Path(position['battle']) / 'result.json')['final_values']
    own, enemy = intervals(rows, final, position['turn'])['terminal_loss_pct']
    return rows, (enemy, own)


def table_for(positions, battles, count):
    table = {}
    for p in positions:
        base_rows, truth = recorded(p)
        control = battles / f"control-{p['id']}"
        if control.exists():
            z = outcome(p, base_rows, control, p['baseline'])
            require(z is not None and (z['enemy'], z['own']) == truth,
                    'control replay differs from the recording: ' + p['id'])
        table[p['id']] = {
            'seeds': {block: O.seeds(block, count) for block in O.BLOCKS},
            'actions': {str(a): {block: [outcome(p, base_rows, battles / f"{p['id']}-a{a}-r{s}", a, s)
                                         for s in O.seeds(block, count)] for block in O.BLOCKS}
                        for a in actions_of(p)}}
    return table


def approved(report_path, engine):
    """The worker that passed check_reseed.py on exactly this engine."""
    require(report_path.is_file(), 'run check_reseed.py first: reseeding is not verified')
    report = C.load(report_path)
    require(report['status'] == 'PASS', 'reseed check did not pass')
    require(report['binaries'] == engine.binaries(), 'engine changed since the reseed check')
    script = Path(report['script'])
    require(C.T.digest(script) == report['script_sha256'], 'battle script changed since the reseed check')
    return script


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root', type=Path, required=True)
    p.add_argument('--run', required=True)
    p.add_argument('--seeds', type=int, default=8, help='continuations per action in EACH of select and eval')
    p.add_argument('--limit', type=int, help='pilot: only the first N positions')
    p.add_argument('--workers', type=int, default=8)
    p.add_argument('--plan', action='store_true')
    a = p.parse_args()
    out = C.out_dir(a.root, a.run)
    positions = C.load(out / 'positions.json')[:a.limit]
    if a.plan:
        print('PLAN', len(jobs_for(positions, a.seeds, RESEED_WORKER)), 'battles for', len(positions), 'positions')
        return
    for x in positions:
        for team, path in x['models'].items():
            require(C.T.digest(path) == x['model_sha256'][team], 'frozen continuation weights changed')
    from engine import Engine
    engine = Engine(a.root, out, a.workers)
    script = approved(out / 'reseed-check.json', engine)
    cost = engine.run(jobs_for(positions, a.seeds, script))
    if cost:
        history = C.load(out / 'engine-cost.json') if (out / 'engine-cost.json').exists() else []
        C.dump(out / 'engine-cost.json', history + [cost])
    table = table_for(positions, out / 'battles', a.seeds)
    C.dump(out / 'table.json', table)
    short = sum(not (O.complete(e, 'select') and O.complete(e, 'eval')) for e in table.values())
    capped = sum(r is None for e in table.values() for x in e['actions'].values() for b in O.BLOCKS for r in x[b])
    print('TABLE', len(table), 'positions,', capped, 'round-limit runs,', short,
          'positions below the seed minimum ->', out / 'table.json')


if __name__ == '__main__':
    main()
