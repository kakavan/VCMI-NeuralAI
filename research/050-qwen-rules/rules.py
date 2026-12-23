#!/usr/bin/env python3
"""Steps 4-6: Qwen proposes declarative rules from TRAIN positions; Python judges them.

A rule is data, never code. TEST results are reported but never written to the memory Qwen reads.
"""
import argparse
import json
from pathlib import Path
import numpy as np

import common as C
import qwen as Q
from common import require
from compare import complete, score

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


def judge(rule, positions, table):
    groups, applied, changed, better, worse = {}, 0, 0, 0, 0
    for p in positions:
        action = apply(rule, p['context'], p['actions'], [p['baseline']] + p['alternatives'])
        if action is None:
            continue
        applied += 1
        s = score(p, table[p['id']], action)
        groups.setdefault(p['battle'], []).append(s['gain'])
        if action != p['baseline']:
            changed += 1
            better += s['improved']
            base, o = table[p['id']][str(p['baseline'])], table[p['id']][str(action)]
            worse += C.better((base['enemy'], base['own']), (o['enemy'], o['own']))
    result = {'applied': applied, 'changed': changed, 'better': int(better), 'worse': int(worse)}
    if not applied:
        return dict(result, mean_gain_pp=None, ci95=None, verdict='NOT_APPLICABLE')
    mean, ci = C.interval(groups)
    verdict = 'INCONCLUSIVE'
    if applied >= MIN_APPLIED and changed >= MIN_CHANGED:
        verdict = 'CONFIRMED' if ci[0] > 0 else 'REFUTED' if mean <= 0 else 'INCONCLUSIVE'
    return dict(result, mean_gain_pp=mean, ci95=ci, verdict=verdict)


def lessons(positions, table, limit=24):
    """What Qwen sees: TRAIN positions only, best verified alternative against the recorded choice."""
    examples, deltas = [], {}
    for p in positions:
        require(p['split'] == 'train', 'test position offered to rule synthesis')
        outcomes = table[p['id']]
        base = outcomes[str(p['baseline'])]
        best = max(p['alternatives'], key=lambda a: (outcomes[str(a)]['enemy'], -outcomes[str(a)]['own'], -a))
        o = outcomes[str(best)]
        found = C.better((o['enemy'], o['own']), (base['enemy'], base['own']))
        if found:
            for k in FEATURES:
                deltas.setdefault(k, []).append(p['actions'][str(best)]['features'][k]
                                                - p['actions'][str(p['baseline'])]['features'][k])
        compact = lambda a: {'type': p['actions'][str(a)]['type'],
                             **{k: round(v, 2) for k, v in p['actions'][str(a)]['features'].items() if round(v, 2)}}
        examples.append((abs(o['enemy'] - base['enemy']),
                         {'context': p['context'], 'recorded': compact(p['baseline']), 'alternative': compact(best),
                          'enemy_loss_change_pp': round(o['enemy'] - base['enemy'], 1),
                          'alternative_was_better': found}))
    examples.sort(key=lambda x: -x[0])
    return {'positions': len(positions),
            'mean_feature_change_when_better': {k: round(float(np.mean(v)), 3) for k, v in deltas.items()},
            'examples': [e for _, e in examples[:limit]]}


def read_memory(path, limit=30):
    """Latest verdict per rule, confirmations and refutations first."""
    if not path.exists():
        return []
    latest = {}
    for line in path.read_text().splitlines():
        entry = json.loads(line)
        require(entry['split'] == 'train', 'memory must hold train evidence only')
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
    used = [x for x in positions if complete(x, table)]
    train = [x for x in used if x['split'] == 'train']
    test = [x for x in used if x['split'] == 'test']
    require(train and test, 'need both splits')
    memory = out.parent / 'memory.jsonl'  # shared by all runs, append only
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
    results, lines = [], []
    for rule in proposed:
        try:
            validate(rule)
        except ValueError as e:
            results.append({'rule': rule, 'rejected': str(e)})
            continue
        on_train, on_test = judge(rule, train, table), judge(rule, test, table)
        results.append({'rule_id': rule_id(rule), 'rule': rule, 'train': on_train, 'test': on_test})
        lines.append(json.dumps({'run': a.run, 'round': a.round, 'split': 'train', 'rule_id': rule_id(rule),
                                 'rule': rule, 'result': on_train}, sort_keys=True))
        print('RULE', rule['name'], 'train', on_train['verdict'], on_train['mean_gain_pp'],
              'test', on_test['verdict'], on_test['mean_gain_pp'], flush=True)
    C.dump(path, {'round': a.round, 'model': record, 'rules': results})
    with memory.open('a') as f:
        f.writelines(line + '\n' for line in lines)
    print('REPORT', path)


if __name__ == '__main__':
    main()
