#!/usr/bin/env python3
"""Step 5: independent trial of one rule: whole new battles, with and without it, both sides.

Default players are the champions G0020 A and G0031 B, checked by SHA-256.
"""
import argparse
import json
from pathlib import Path

import common as C
from common import W, require
from rules import validate, rule_id

CHAMPIONS = {'A': (20, '4b3414160171844d3d564c645dfc79a5c1c88cdefcc7a7ea86767a6d1e60766a'),
             'B': (31, '0c471bc85ff9c0cbac2c7ac62a34c478faf4d49885fe05aef1feb03d8f2db1bd')}


def champions(state):
    models = {}
    for team, (number, sha) in CHAMPIONS.items():
        path = W.generation_weights(state, number, team)
        require(C.T.digest(path) == sha, f'champion {team} weights differ from the approved checksum')
        models[team] = str(path)
    return models


def jobs_for(rule_file, models, seeds):
    """models: {team: weights}. The rule team plays each seed from both sides, with and without."""
    jobs = []
    for team in W.TEAMS:
        other = 'B' if team == 'A' else 'A'
        for seed in seeds:
            for side in (0, 1):
                players = ['model:' + models[team], 'model:' + models[other]]
                if side:
                    players.reverse()
                args = ['--seed', str(seed), '--left', players[0], '--right', players[1]]
                name = f'{team}-{seed}-{side}'
                jobs.append({'id': name + '-plain', 'script': str(C.HERE.parent / '036-progress/exam_dual.py'),
                             'args': args})
                jobs.append({'id': name + '-rule', 'script': str(C.HERE / 'confirm_dual.py'), 'args': args,
                             'env': {'RULE_FILE': str(rule_file), 'RULE_SIDE': str(side)}})
    return jobs


def summarize(battles, seeds):
    groups, teams, pairs, capped = {}, {t: {} for t in W.TEAMS}, 0, 0
    wins = {'plain': 0, 'rule': 0}
    for team in W.TEAMS:
        for seed in seeds:
            for side in (0, 1):
                both = [C.load(battles / f'{team}-{seed}-{side}-{k}' / 'battle/result.json') for k in ('plain', 'rule')]
                if any(r['status'] != 'COMPLETE' for r in both):
                    capped += 1
                    continue
                first = [C.rows_of(battles / f'{team}-{seed}-{side}-{k}' / 'battle')[0]['canonical_sha256']
                         for k in ('plain', 'rule')]
                require(first[0] == first[1], f'initial states differ: {team}-{seed}-{side}')
                pairs += 1
                for kind, result in zip(('plain', 'rule'), both):  # the engine's winner, never a loss threshold
                    require(result['winner'] in (0, 1), 'engine winner')
                    wins[kind] += int(result['winner'] == side)
                gain = both[1]['loss_pct'][1 - side] - both[0]['loss_pct'][1 - side]
                groups.setdefault(seed, []).append(gain)
                teams[team].setdefault(seed, []).append(gain)
    require(groups, 'no complete pairs')
    mean, ci = C.interval(groups)
    verdict = 'INCONCLUSIVE'
    if capped == 0 and len(groups) >= 16:
        verdict = 'CONFIRMED' if ci[0] > 0 else 'REFUTED' if mean <= 0 else 'INCONCLUSIVE'
    by_team = {t: dict(zip(('enemy_gain_pp', 'ci95'), C.interval(g))) for t, g in teams.items() if g}
    return {'pairs': pairs, 'capped_pairs': capped, 'seeds': len(groups), 'enemy_gain_pp': mean, 'ci95': ci,
            'by_team': by_team, 'wins': wins, 'verdict': verdict}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root', type=Path, required=True)
    p.add_argument('--run', required=True)
    p.add_argument('--round', type=int, required=True)
    p.add_argument('--rule-id', required=True)
    p.add_argument('--generation', type=int, help='both teams from this generation instead of the champions')
    p.add_argument('--seeds', type=int, default=16)
    p.add_argument('--first-seed', type=int, default=C.CONFIRM_SEED,
                   help='use a fresh block for every new rule selected after seeing earlier confirmations')
    p.add_argument('--workers', type=int, default=8)
    a = p.parse_args()
    require(1 <= a.seeds <= 64 and C.CONFIRM_SEED <= a.first_seed <= 700000, 'seeds')
    out = C.out_dir(a.root, a.run)
    found = [r for r in C.load(out / f'rules-round{a.round}.json')['rules'] if r.get('rule_id') == a.rule_id]
    require(found, 'rule not in that round')
    rule = validate(found[0]['rule'])
    require(rule_id(rule) == a.rule_id, 'rule id')
    state = W.state_dir(a.root)
    players = f'G{a.generation:04d}' if a.generation else 'champions'
    target = out / f'confirm-{a.rule_id}-{players}-{a.first_seed}'
    target.mkdir(parents=True, exist_ok=True)
    rule_file = target / 'rule.json'
    C.dump(rule_file, rule)
    models = ({t: str(W.generation_weights(state, a.generation, t)) for t in W.TEAMS} if a.generation
              else champions(state))
    seeds = [a.first_seed + i for i in range(a.seeds)]
    from engine import Engine
    Engine(a.root, target, a.workers).run(jobs_for(rule_file, models, seeds))
    report = {'rule_id': a.rule_id, 'rule': rule, 'players': players,
              'models': {t: C.T.digest(v) for t, v in models.items()}, 'seeds': seeds,
              **summarize(target / 'battles', seeds)}
    C.dump(target / 'report.json', report)
    with (out.parent / 'ledger.jsonl').open('a') as f:  # not memory.jsonl: held-out evidence stays unseen
        f.write(json.dumps({'run': a.run, 'independent_trial': report}, sort_keys=True) + '\n')
    print('CONFIRM', report['verdict'], report['enemy_gain_pp'], report['ci95'], '->', target / 'report.json')


if __name__ == '__main__':
    main()
