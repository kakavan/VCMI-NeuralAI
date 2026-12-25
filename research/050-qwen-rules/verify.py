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
from castle_replay003 import intervals, replay_action, signature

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
    """Losses and the engine's winner after the decision, or None if the branch hit the round limit."""
    meta = C.load(case / 'lifecycle.json')
    if reseed is not None:
        # Without the worker's own receipt the run would silently repeat the recorded RNG.
        # Extra proof fields may be added later; seed and turn must match.
        path = case / 'battle/reseed.json'
        receipt = C.load(path) if path.is_file() else {}
        require(receipt.get('seed') == reseed and receipt.get('turn') == position['turn'],
                'reseed was not applied: ' + case.name)
    if meta['round_limit']:
        return None
    rows = C.rows_of(case / 'battle')
    turn = position['turn']
    require(len(rows) >= turn and rows[turn - 1]['chosen'] == action, 'branch not reached')
    for row in rows[:turn]:
        require(row['chosen'] == replay_action(row, baseline_rows, turn, action), 'branch prefix')
    result = C.load(case / 'battle/result.json')
    final, winner = result['final_values'], result['winner']
    require(winner in (0, 1) and final[1 - winner] == 0, 'engine winner')
    own, enemy = intervals(rows, final, turn)['terminal_loss_pct']
    return {'enemy': enemy, 'own': own, 'win': int(winner == position['side']), 'seconds': meta['seconds']}


def recorded(position):
    rows = C.rows_of(position['battle'])
    result = C.load(Path(position['battle']) / 'result.json')
    return rows, result


def trajectory(rows, result):
    """Every decision with its full state and choice, then how the battle ended."""
    return [(signature(r), r['chosen']) for r in rows], result['final_values'], result['winner']


def reproduces(position, case):
    """An untouched run must equal the whole recorded battle, not only its end."""
    if C.load(case / 'lifecycle.json')['round_limit']:
        return False
    return trajectory(C.rows_of(case / 'battle'), C.load(case / 'battle/result.json')) == \
        trajectory(*recorded(position))


def table_for(positions, battles, count):
    table = {}
    for p in positions:
        base_rows, _ = recorded(p)
        control = battles / f"control-{p['id']}"
        if control.exists():
            require(reproduces(p, control), 'control replay differs from the recording: ' + p['id'])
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
    require(report['engine'] == engine.identity(), 'engine or build changed since the reseed check')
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
    p.add_argument('--gym-lab', type=Path, help='separate experimental Gym build; default: the working one')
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
    engine = Engine(a.root, out, a.workers, a.gym_lab)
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
