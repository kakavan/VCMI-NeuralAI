#!/usr/bin/env python3
"""Step 5: paired battles on new seeds, with and without one rule, both sides."""
import argparse
from pathlib import Path

import common as C
from common import W, require
from rules import validate, rule_id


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
    groups, pairs, capped = {}, 0, 0
    for team in W.TEAMS:
        for seed in seeds:
            for side in (0, 1):
                both = [C.load(battles / f'{team}-{seed}-{side}-{k}' / 'battle/result.json') for k in ('plain', 'rule')]
                if any(r['status'] != 'COMPLETE' for r in both):
                    capped += 1
                    continue
                pairs += 1
                groups.setdefault(seed, []).append(both[1]['loss_pct'][1 - side] - both[0]['loss_pct'][1 - side])
    require(groups, 'no complete pairs')
    mean, ci = C.interval(groups)
    verdict = 'INCONCLUSIVE'
    if capped == 0 and len(groups) >= 16:
        verdict = 'CONFIRMED' if ci[0] > 0 else 'REFUTED' if mean <= 0 else 'INCONCLUSIVE'
    return {'pairs': pairs, 'capped_pairs': capped, 'seeds': len(groups), 'enemy_gain_pp': mean, 'ci95': ci,
            'verdict': verdict}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root', type=Path, required=True)
    p.add_argument('--run', required=True)
    p.add_argument('--round', type=int, required=True)
    p.add_argument('--rule-id', required=True)
    p.add_argument('--generation', type=int, help='default: latest')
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
    number = a.generation or W.latest(state)['generation']
    target = out / f'confirm-{a.rule_id}-G{number:04d}-{a.first_seed}'
    target.mkdir(parents=True, exist_ok=True)
    rule_file = target / 'rule.json'
    C.dump(rule_file, rule)
    models = {t: str(W.generation_weights(state, number, t)) for t in W.TEAMS}
    seeds = [a.first_seed + i for i in range(a.seeds)]
    from engine import Engine
    Engine(a.root, target, a.workers).run(jobs_for(rule_file, models, seeds))
    report = {'rule_id': a.rule_id, 'rule': rule, 'generation': number,
              'models': {t: C.T.digest(v) for t, v in models.items()}, 'seeds': seeds,
              **summarize(target / 'battles', seeds)}
    C.dump(target / 'report.json', report)
    print('CONFIRM', report['verdict'], report['enemy_gain_pp'], report['ci95'], '->', target / 'report.json')


if __name__ == '__main__':
    main()
