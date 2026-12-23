#!/usr/bin/env python3
"""Step 3a: Qwen picks one alternative per position. Reads positions only, never outcomes."""
import argparse
import json
from pathlib import Path

import common as C
import qwen as Q
from common import require
from castle_context011 import scene, FIELDS

SYSTEM = ('Heroes III Castle battle, no heroes. Choose the one candidate action id that most increases the '
          "enemy army's final loss, then reduces own loss. Types: 0 wait, 1 defend, 2 move, 3 melee, 4 shoot. "
          'Features are computed before the action; geometry features are proxies; pred_* are network guesses. '
          'Return only JSON.')


def creature_names():
    from castle_common import KNOWLEDGE
    return [x['upgrade'] for x in KNOWLEDGE['levels']]


def view(position, names):
    """Board and candidates. Contains no outcome and no recorded choice."""
    battle = Path(position['battle'])
    rows = C.rows_of(battle)
    row = rows[position['turn'] - 1]
    graph = C.read_graph(battle, row)
    board = json.loads((battle / f"board-{position['turn']:04d}.json").read_text())
    actions = sorted(position['alternatives'])
    sc = scene(graph, row, board, names, set(actions))
    candidates = []
    for a in actions:
        info = position['actions'][str(a)]
        values = {k: v for k, v in info['features'].items()
                  if v != 0 and not (k.startswith('pred_') and not 0 <= v <= 1)}
        candidates.append(dict(id=a, **sc['actions'][str(a)], features=values))
    return {'round': row['round'], 'side': row['side'], 'actor': sc['actor'], 'stack_columns': list(FIELDS),
            'stacks': sc['stacks'], 'hex': 'index=15*y+x', 'candidates': candidates}


def schema(ids):
    return {'type': 'object', 'additionalProperties': False, 'required': ['id', 'reason'],
            'properties': {'id': {'type': 'integer', 'enum': sorted(ids)},
                           'reason': {'type': 'string', 'maxLength': 300}}}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root', type=Path, required=True)
    p.add_argument('--run', required=True)
    p.add_argument('--name', required=True, help='e.g. nothink or budget2048')
    p.add_argument('--budget', type=int, required=True, help='thinking tokens; 0 turns thinking off')
    p.add_argument('--url', default=Q.URL)
    p.add_argument('--server-pid', type=int)
    a = p.parse_args()
    require(a.budget >= 0 and a.name.replace('_', '').isalnum(), 'arguments')
    out = C.out_dir(a.root, a.run)
    positions = C.load(out / 'positions.json')
    path = out / f'select-{a.name}.json'
    done = C.load(path) if path.exists() else {'budget': a.budget, 'choices': {}}
    require(done['budget'] == a.budget, 'this --name was used with another budget')
    names = creature_names()
    for i, x in enumerate(positions):
        if x['id'] in done['choices']:
            continue
        answer, record = Q.ask(Q.payload(SYSTEM, view(x, names), schema(x['alternatives']), a.budget),
                               a.url, a.server_pid)
        if record.get('transport'):
            raise SystemExit('Qwen request failed, nothing recorded; rerun to resume: ' + record['error'])
        action = answer.get('id') if isinstance(answer, dict) else None
        record.update(action=action if action in x['alternatives'] else None)
        done['choices'][x['id']] = record
        C.dump(path, done)
        print('SELECT', a.name, i + 1, '/', len(positions), record['action'],
              round(record['seconds'], 1), 's', flush=True)


if __name__ == '__main__':
    main()
