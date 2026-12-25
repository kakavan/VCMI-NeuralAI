#!/usr/bin/env python3
"""Gate before verify.py: does reseeding really give repeatable, different continuations?

The battle script must reseed the engine RNG once, at decision CASTLE_RESEED_TURN, before the
action is resolved, with value CASTLE_RESEED, and then write
  battle/reseed.json    {"seed": N, "turn": T}
  battle/root-roll.json {"turn": T, "draws": [{"stream": "damage", "value": 17}, ...]}
where draws are the random numbers the ENGINE actually drew while resolving the root action
(a proposal: the exact proof is to be agreed once the hook exists).
Without those variables it must behave like castle_dual011.py.
"""
import argparse
from pathlib import Path

import common as C
import verify
from common import require

SEEDS = (900001, 900002, 900003, 900004)  # only for this check, never used for research
ATTACKS = (3, 4)
MIN_POSITIONS = 6
MIN_ATTACKS = 2
DAMAGE = 'damage'


def is_attack(p):
    return p['actions'][str(p['baseline'])]['type'] in ATTACKS


def pick(positions, count, exclude=()):
    """Attack decisions first: their damage roll must react to the seed."""
    positions = [p for p in positions if p['id'] not in exclude]
    return ([p for p in positions if is_attack(p)] + [p for p in positions if not is_attack(p)])[:count]


def jobs_for(positions, script):
    jobs = []
    for p in positions:
        jobs.append(verify.job_of(p, p['baseline'], f"rs-{p['id']}-none", None, script))
        for s in SEEDS:
            jobs.append(verify.job_of(p, p['baseline'], f"rs-{p['id']}-{s}", s, script))
        jobs.append(verify.job_of(p, p['baseline'], f"rs-{p['id']}-{SEEDS[0]}-again", SEEDS[0], script))
    return jobs


def draws_of(case, turn):
    """The engine's own record of the root action's random numbers, or None if there is none."""
    path = case / 'battle/root-roll.json'
    if not path.is_file():
        return None
    data = C.load(path)
    draws = data.get('draws')
    if data.get('turn') != turn or not isinstance(draws, list) or \
            not all(isinstance(d, dict) and set(d) >= {'stream', 'value'} for d in draws):
        return None
    return [(str(d['stream']), d['value']) for d in draws]


def trace(case):
    """Everything that must repeat, or None for a capped battle: None never counts as equal."""
    if C.load(case / 'lifecycle.json')['round_limit']:
        return None
    return verify.trajectory(C.rows_of(case / 'battle'), C.load(case / 'battle/result.json'))


def evaluate(positions, battles):
    problems, capped, roll_varies, end_varies, seen, varied = [], 0, 0, 0, set(), set()
    if len(positions) < MIN_POSITIONS or sum(map(is_attack, positions)) < MIN_ATTACKS:
        problems.append(f'need {MIN_POSITIONS} positions with at least {MIN_ATTACKS} attacks')
    for p in positions:
        base_rows, _ = verify.recorded(p)
        case = lambda tag: battles / f"rs-{p['id']}-{tag}"
        turn, name = p['turn'], p['id']
        if not verify.reproduces(p, case('none')):
            problems.append(name + ': without reseed the whole recorded battle is not reproduced')
        for s in SEEDS:
            verify.outcome(p, base_rows, case(s), p['baseline'], s)  # receipt and unchanged prefix
        verify.outcome(p, base_rows, case(f'{SEEDS[0]}-again'), p['baseline'], SEEDS[0])
        first, again = trace(case(SEEDS[0])), trace(case(f'{SEEDS[0]}-again'))
        if first is None or again is None:
            problems.append(name + ': a repeated run hit the round limit, repeatability is unknown (--exclude it)')
        elif first != again:
            problems.append(name + ': the same seed gave two different battles')
        traces = [t for t in (trace(case(s)) for s in SEEDS) if t is not None]
        capped += len(SEEDS) - len(traces)
        if len(traces) < len(SEEDS) - 1:
            problems.append(name + ': more than one seed hit the round limit (--exclude it)')
        end_varies += len({str(t[1:]) for t in traces}) > 1
        rolls = {s: draws_of(case(s), turn) for s in SEEDS}
        if any(r is None for r in rolls.values()) or draws_of(case(f'{SEEDS[0]}-again'), turn) is None:
            problems.append(name + ': no engine record of the root action draws (root-roll.json)')
            continue
        if rolls[SEEDS[0]] != draws_of(case(f'{SEEDS[0]}-again'), turn):
            problems.append(name + ': the same seed gave different root draws')
        streams = {stream for r in rolls.values() for stream, _ in r}
        seen |= streams
        for stream in streams:
            if len({str([v for n, v in r if n == stream]) for r in rolls.values()}) > 1:
                varied.add(stream)
        if is_attack(p):
            if not all(any(n == DAMAGE for n, _ in r) for r in rolls.values()):
                problems.append(name + ': attack without a recorded damage draw')
            # The FIRST value: minstd seeded with neighbouring numbers repeats it and only later ones differ.
            roll_varies += len({next((v for n, v in r if n == DAMAGE), None) for r in rolls.values()}) > 1
    if not roll_varies:
        problems.append('no attack position: the first root damage draw never changed with the seed')
    if not end_varies:
        problems.append('the end of the battle never changed with the seed')
    return {'status': 'FAIL' if problems else 'PASS', 'problems': problems, 'positions': [p['id'] for p in positions],
            'capped_runs': capped, 'roll_varies': roll_varies, 'end_varies': end_varies,
            'streams_drawn': sorted(seen), 'streams_that_varied': sorted(varied)}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root', type=Path, required=True)
    p.add_argument('--run', required=True)
    p.add_argument('--script', type=Path, default=verify.RESEED_WORKER)
    p.add_argument('--positions', type=int, default=6)
    p.add_argument('--workers', type=int, default=8)
    p.add_argument('--gym-lab', type=Path, help='separate experimental Gym build; default: the working one')
    p.add_argument('--exclude', action='append', default=[], help='position id to replace, e.g. a capped one')
    a = p.parse_args()
    require(a.script.is_file(), f'no reseed-capable battle script at {a.script}; see the README contract')
    out = C.out_dir(a.root, a.run)
    positions = pick(C.load(out / 'positions.json'), a.positions, a.exclude)
    from engine import Engine
    engine = Engine(a.root, out, a.workers, a.gym_lab)
    identity = {'engine': engine.identity(), 'script': str(a.script.resolve()),
                'script_sha256': C.T.digest(a.script)}
    # A new engine or script gets new job folders, so old results are never taken for new ones.
    tag = C.digest_json(identity)[:8]
    engine.out = out / f'reseed-{tag}'
    engine.out.mkdir(parents=True, exist_ok=True)
    engine.run(jobs_for(positions, a.script.resolve()))
    report = dict(evaluate(positions, engine.out / 'battles'), excluded=a.exclude, **identity)
    C.dump(out / 'reseed-check.json', report)
    print('RESEED_CHECK', report['status'], report['problems'], '->', out / 'reseed-check.json')
    require(report['status'] == 'PASS', 'reseed check failed')


if __name__ == '__main__':
    main()
