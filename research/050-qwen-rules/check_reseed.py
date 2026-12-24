#!/usr/bin/env python3
"""Gate before verify.py: does reseeding really give repeatable, different continuations?

The battle script must reseed the engine RNG once, at decision CASTLE_RESEED_TURN, before the
action is resolved, with value CASTLE_RESEED, and then write battle/reseed.json
{"seed": N, "turn": T}. Without those variables it must behave like castle_dual011.py.
"""
import argparse
from pathlib import Path

import common as C
import verify
from common import require

SEEDS = (900001, 900002, 900003, 900004)  # only for this check, never used for research
ATTACKS = (3, 4)


def pick(positions, count):
    """Attack decisions first: their damage roll must react to the seed."""
    attacks = [p for p in positions if p['actions'][str(p['baseline'])]['type'] in ATTACKS]
    others = [p for p in positions if p not in attacks]
    return (attacks + others)[:count]


def jobs_for(positions, script):
    jobs = []
    for p in positions:
        jobs.append(verify.job_of(p, p['baseline'], f"rs-{p['id']}-none", None, script))
        for s in SEEDS:
            jobs.append(verify.job_of(p, p['baseline'], f"rs-{p['id']}-{s}", s, script))
        jobs.append(verify.job_of(p, p['baseline'], f"rs-{p['id']}-{SEEDS[0]}-again", SEEDS[0], script))
    return jobs


def trace(case):
    """Everything that must repeat: each decision's state and choice, and the end values."""
    if C.load(case / 'lifecycle.json')['round_limit']:
        return None
    rows = C.rows_of(case / 'battle')
    return ([(r['canonical_sha256'], r['chosen'], r['values']) for r in rows],
            C.load(case / 'battle/result.json')['final_values'])


def evaluate(positions, battles):
    problems, roll_varies, end_varies = [], 0, 0
    for p in positions:
        base_rows, truth = verify.recorded(p)
        case = lambda tag: battles / f"rs-{p['id']}-{tag}"
        control = verify.outcome(p, base_rows, case('none'), p['baseline'])
        if control is None or (control['enemy'], control['own']) != truth:
            problems.append(p['id'] + ': without reseed the recording is not reproduced')
        for s in SEEDS:
            verify.outcome(p, base_rows, case(s), p['baseline'], s)  # receipt and unchanged prefix
        verify.outcome(p, base_rows, case(f'{SEEDS[0]}-again'), p['baseline'], SEEDS[0])
        if trace(case(SEEDS[0])) != trace(case(f'{SEEDS[0]}-again')):
            problems.append(p['id'] + ': the same seed gave two different battles')
        traces = [t for t in (trace(case(s)) for s in SEEDS) if t is not None]
        turn = p['turn']
        after = {str(t[0][turn][2]) if len(t[0]) > turn else str(t[1]) for t in traces}
        roll_varies += len(after) > 1 and p['actions'][str(p['baseline'])]['type'] in ATTACKS
        end_varies += len({str(t[1]) for t in traces}) > 1
    if not roll_varies:
        problems.append('no attack position: the root action roll never changed with the seed')
    if not end_varies:
        problems.append('final army values never changed with the seed')
    return {'status': 'FAIL' if problems else 'PASS', 'problems': problems, 'positions': [p['id'] for p in positions],
            'roll_varies': roll_varies, 'end_varies': end_varies}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root', type=Path, required=True)
    p.add_argument('--run', required=True)
    p.add_argument('--script', type=Path, default=verify.RESEED_WORKER)
    p.add_argument('--positions', type=int, default=6)
    p.add_argument('--workers', type=int, default=8)
    a = p.parse_args()
    require(a.script.is_file(), f'no reseed-capable battle script at {a.script}; see the README contract')
    out = C.out_dir(a.root, a.run)
    positions = pick(C.load(out / 'positions.json'), a.positions)
    from engine import Engine
    engine = Engine(a.root, out, a.workers)
    identity = {'binaries': engine.binaries(), 'script': str(a.script.resolve()),
                'script_sha256': C.T.digest(a.script)}
    # A new engine or script gets new job folders, so old results are never taken for new ones.
    tag = C.digest_json(identity)[:8]
    engine.out = out / f'reseed-{tag}'
    engine.out.mkdir(parents=True, exist_ok=True)
    engine.run(jobs_for(positions, a.script.resolve()))
    report = dict(evaluate(positions, engine.out / 'battles'), **identity)
    C.dump(out / 'reseed-check.json', report)
    print('RESEED_CHECK', report['status'], report['problems'], '->', out / 'reseed-check.json')
    require(report['status'] == 'PASS', 'reseed check failed')


if __name__ == '__main__':
    main()
