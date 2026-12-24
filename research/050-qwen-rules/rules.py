#!/usr/bin/env python3
"""Steps 4-6: Qwen proposes declarative rules from TRAIN positions; Python judges them.

A rule is data, never code. Qwen and its memory see only TRAIN positions on SELECT seeds. Results
on EVAL seeds and on TEST positions go to the ledger, which Qwen never reads.
"""
import argparse
import json
from pathlib import Path
import numpy as np

import common as C
import qwen as Q
from common import require
import outcomes as O
from compare import score

OPS = {'<=': lambda a, b: a <= b, '>=': lambda a, b: a >= b, '==': lambda a, b: abs(a - b) < 1e-9}
FEATURES = tuple(C.ACTION_FEATURES)
CONTEXT = tuple(C.CONTEXT_FEATURES)
MIN_APPLIED = 10
MIN_CHANGED = 5


def condition_schema(names):
    return {'type': 'object', 'additionalProperties': False, 'required': ['feature', 'op', 'value'],
            'properties': {'feature': {'enum': list(names)}, 'op': {'enum': list(OPS)}, 'value': {'type': 'number'}}}


def schema():
    rule = {'type': 'object', 'additionalProperties': False,
            'required': ['name', 'when', 'action_types', 'require', 'prefer', 'direction', 'hypothesis'],
            'properties': {'name': {'type': 'string', 'maxLength': 60},
                           'when': {'type': 'array', 'maxItems': 3, 'items': condition_schema(CONTEXT)},
                           'action_types': {'type': 'array', 'minItems': 1, 'maxItems': 5,
                                            'items': {'type': 'integer', 'enum': [0, 1, 2, 3, 4]}},
                           'require': {'type': 'array', 'maxItems': 3, 'items': condition_schema(FEATURES)},
                           'prefer': {'enum': list(FEATURES)}, 'direction': {'enum': ['max', 'min']},
                           'hypothesis': {'type': 'string', 'maxLength': 300}}}
    return {'type': 'object', 'additionalProperties': False, 'required': ['rules'],
            'properties': {'rules': {'type': 'array', 'minItems': 1, 'maxItems': 6, 'items': rule}}}


def validate(rule):
    """Strict check independent of the server grammar."""
    require(isinstance(rule, dict) and set(rule) ==
            {'name', 'when', 'action_types', 'require', 'prefer', 'direction', 'hypothesis'}, 'rule keys')
    require(isinstance(rule['name'], str) and 0 < len(rule['name']) <= 60, 'name')
    require(isinstance(rule['hypothesis'], str) and len(rule['hypothesis']) <= 300, 'hypothesis')
    types = rule['action_types']
    require(isinstance(types, list) and types and all(type(t) is int and 0 <= t <= 4 for t in types), 'types')
    for key, names in (('when', CONTEXT), ('require', FEATURES)):
        require(isinstance(rule[key], list) and len(rule[key]) <= 3, key)
        for c in rule[key]:
            require(isinstance(c, dict) and set(c) == {'feature', 'op', 'value'}, 'condition keys')
            require(c['feature'] in names and c['op'] in OPS, 'condition feature/op')
            require(type(c['value']) in (int, float) and np.isfinite(c['value']), 'condition value')
    require(rule['prefer'] in FEATURES and rule['direction'] in ('max', 'min'), 'preference')
    return rule


def rule_id(rule):
    logic = {k: rule[k] for k in ('when', 'action_types', 'require', 'prefer', 'direction')}
    logic['action_types'] = sorted(set(logic['action_types']))
    for k in ('when', 'require'):
        logic[k] = sorted(logic[k], key=lambda c: json.dumps(c, sort_keys=True))
    return C.digest_json(logic)[:16]


def apply(rule, context, actions, order):
    """The action the rule picks among `order` (baseline first), or None if it does not apply."""
    if not all(OPS[c['op']](context[c['feature']], c['value']) for c in rule['when']):
        return None
    matches = [a for a in order
               if actions[str(a)]['type'] in rule['action_types']
               and all(OPS[c['op']](actions[str(a)]['features'][c['feature']], c['value']) for c in rule['require'])]
    if not matches:
        return None
    sign = 1 if rule['direction'] == 'max' else -1
    # max() keeps the first of equals, so a tie leaves the baseline in place.
    return max(matches, key=lambda a: sign * actions[str(a)]['features'][rule['prefer']])


def judge(rule, positions, table, block):
    """One rule on one seed block. Positions without enough finished seeds are left out."""
    groups, applied, changed, skipped = {}, 0, 0, 0
    count = {'better': 0, 'worse': 0, 'stable_better': 0, 'stable_worse': 0}
    for p in positions:
        entry = table[p['id']]
        if not O.complete(entry, block):
            skipped += 1
            continue
        action = apply(rule, p['context'], p['actions'], [p['baseline']] + p['alternatives'])
        if action is None:
            continue
        applied += 1
        s = score(p, entry, action, block)
        groups.setdefault(p['battle'], []).append(s['gain'])
        if action != p['baseline']:
            changed += 1
            count['better'] += int(s['improved'])
            count['worse'] += int(C.better(O.mean(entry, block, p['baseline']), O.mean(entry, block, action)))
            count['stable_better'] += int(s['stable_better'])
            count['stable_worse'] += int(s['stable_worse'])
    result = {'applied': applied, 'changed': changed, 'skipped': skipped, **count}
    if not applied:
        return dict(result, mean_gain_pp=None, ci95=None, verdict='NOT_APPLICABLE')
    mean, ci = C.interval(groups)
    verdict = 'INCONCLUSIVE'
    if applied >= MIN_APPLIED and changed >= MIN_CHANGED:
        verdict = 'CONFIRMED' if ci[0] > 0 else 'REFUTED' if mean <= 0 else 'INCONCLUSIVE'
    return dict(result, mean_gain_pp=mean, ci95=ci, verdict=verdict)


def lessons(positions, table, limit=24):
    """What Qwen sees: TRAIN positions, SELECT seeds only; reliable successes and failures."""
    examples, deltas = [], {'positive': {}, 'negative': {}}
    positions = [p for p in positions if O.complete(table[p['id']], 'select')]
    for p in positions:
        require(p['split'] == 'train', 'test position offered to rule synthesis')
        entry, base = table[p['id']], p['baseline']
        stats = {a: O.paired(entry, 'select', a, base) for a in p['alternatives']}
        compact = lambda a: {'type': p['actions'][str(a)]['type'],
                             **{k: round(v, 2) for k, v in p['actions'][str(a)]['features'].items() if round(v, 2)}}
        for a, s in stats.items():
            if s['verdict'] in deltas:
                for k in FEATURES:
                    deltas[s['verdict']].setdefault(k, []).append(
                        p['actions'][str(a)]['features'][k] - p['actions'][str(base)]['features'][k])
        ranked = sorted(stats, key=lambda a: (stats[a]['gain'], -stats[a]['own_change'], -a))
        for a in dict.fromkeys([ranked[-1], ranked[0]]):  # the best and the worst alternative
            s = stats[a]
            examples.append((s['verdict'] != 'unclear', abs(s['gain']),
                             {'context': p['context'], 'recorded': compact(base), 'alternative': compact(a),
                              'enemy_loss_change_pp': round(s['gain'], 1), 'own_loss_change_pp': round(s['own_change'], 1),
                              'seeds': s['seeds'], 'better_share': round(s['better_share'], 2),
                              'worse_share': round(s['worse_share'], 2), 'evidence': s['verdict']}))
    examples.sort(key=lambda x: (not x[0], -x[1]))
    # Half successes, half failures where both exist, so the failures are not crowded out.
    good = [e for _, _, e in examples if e['enemy_loss_change_pp'] > 0]
    bad = [e for _, _, e in examples if e['enemy_loss_change_pp'] <= 0]
    half = limit // 2
    picked = good[:max(half, limit - len(bad))] + bad[:max(half, limit - len(good))]
    average = lambda d: {k: round(float(np.mean(v)), 3) for k, v in d.items()}
    return {'positions': len(positions),
            'mean_feature_change_when_reliably_better': average(deltas['positive']),
            'mean_feature_change_when_reliably_worse': average(deltas['negative']),
            'examples': picked[:limit]}


def read_memory(path, limit=30):
    """Latest verdict per rule, confirmations and refutations first."""
    if not path.exists():
        return []
    latest = {}
    for line in path.read_text().splitlines():
        entry = json.loads(line)
        require(entry['split'] == 'train' and entry['block'] == 'select', 'memory must hold train/select evidence only')
        old = latest.get(entry['rule_id'], {'confirmed': set(), 'refuted': set()})
        # One position set (run) counts once, however often the rule is proposed on it.
        seen = {k: set(old[k]) for k in ('confirmed', 'refuted')}
        if entry['result']['verdict'] in ('CONFIRMED', 'REFUTED'):
            seen[entry['result']['verdict'].lower()].add(entry['run'])
        latest[entry['rule_id']] = dict(entry, **seen)
    ordered = sorted(latest.values(), key=lambda e: e['result']['verdict'] not in ('CONFIRMED', 'REFUTED'))
    return [{'rule': e['rule'], 'confirmations': len(e['confirmed']), 'refutations': len(e['refuted']),
             'last': {k: e['result'][k] for k in ('verdict', 'applied', 'mean_gain_pp')}} for e in ordered[:limit]]


SYSTEM = ('You study Heroes III Castle battles without heroes. Propose tactical rules that would pick a better '
          'action than the recorded policy. A rule applies when every "when" condition holds for the position; '
          'among actions of action_types meeting every "require" condition it takes the max or min of "prefer". '
          'Types: 0 wait, 1 defend, 2 move, 3 melee, 4 shoot. Use only listed features. Do not repeat refuted '
          'rules; refine them if the evidence suggests why they failed. Return only JSON.')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root', type=Path, required=True)
    p.add_argument('--run', required=True)
    p.add_argument('--round', type=int, required=True)
    p.add_argument('--budget', type=int, default=4096)
    p.add_argument('--url', default=Q.URL)
    p.add_argument('--server-pid', type=int)
    p.add_argument('--rules-file', type=Path, help='judge hand-written rules instead of asking Qwen')
    a = p.parse_args()
    out = C.out_dir(a.root, a.run)
    positions = C.load(out / 'positions.json')
    table = C.load(out / 'table.json')
    used = [x for x in positions if x['id'] in table]
    train = [x for x in used if x['split'] == 'train']
    test = [x for x in used if x['split'] == 'test']
    require(train and test, 'need both splits')
    memory = out.parent / 'memory.jsonl'  # shared by all runs, append only; Qwen reads this
    ledger = out.parent / 'ledger.jsonl'  # every result, positive or negative; Qwen never reads it
    path = out / f'rules-round{a.round}.json'
    require(not path.exists(), 'round already recorded')
    if a.rules_file:
        proposed, record = C.load(a.rules_file)['rules'], {'source': str(a.rules_file)}
    else:
        user = {'features': list(FEATURES), 'context_features': list(CONTEXT),
                'memory': read_memory(memory), 'train': lessons(train, table)}
        answer, record = Q.ask(Q.payload(SYSTEM, user, schema(), a.budget, 3000), a.url, a.server_pid)
        record['request'] = user
        if not isinstance(answer, dict):
            C.dump(out / f'rules-round{a.round}-failed.json', record)
            raise SystemExit('Qwen gave no valid JSON, see rules-round*-failed.json')
        proposed = answer['rules']
    results, lines, full = [], [], []
    for rule in proposed:
        try:
            validate(rule)
        except ValueError as e:
            results.append({'rule': rule, 'rejected': str(e)})
            full.append({'run': a.run, 'round': a.round, 'rule': rule, 'rejected': str(e)})
            continue
        judged = {'train_select': judge(rule, train, table, 'select'), 'train_eval': judge(rule, train, table, 'eval'),
                  'test_eval': judge(rule, test, table, 'eval')}
        results.append({'rule_id': rule_id(rule), 'rule': rule, **judged})
        base = {'run': a.run, 'round': a.round, 'rule_id': rule_id(rule), 'rule': rule}
        lines.append(dict(base, split='train', block='select', result=judged['train_select']))
        full.append(dict(base, **judged))
        print('RULE', rule['name'], *[f"{k} {v['verdict']} {v['mean_gain_pp']}" for k, v in judged.items()],
              flush=True)
    C.dump(path, {'round': a.round, 'model': record, 'rules': results})
    for target, entries in ((memory, lines), (ledger, full)):
        with target.open('a') as f:
            f.writelines(json.dumps(e, sort_keys=True) + '\n' for e in entries)
    print('REPORT', path)


if __name__ == '__main__':
    main()
