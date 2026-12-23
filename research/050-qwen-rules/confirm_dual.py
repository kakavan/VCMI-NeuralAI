#!/usr/bin/env python3
"""exam_dual battle in which one side's greedy choice may be replaced by one declarative rule."""
import os
import threading

import common as C
import exam_dual
from rules import apply, validate

_local = threading.local()
_tactics, _greedy = exam_dual.tactics, exam_dual.greedy


def tactics(graph, row):
    _local.graph = graph  # exam_dual calls greedy next, in the same thread
    return _tactics(graph, row)


def guard_active(row, previous):
    return row['round'] >= 18 or (len(previous) >= 8 and all(r['values'] == row['values'] for r in previous[-8:]))


def choose(rule, row, previous, z, tactical, graph):
    action = _greedy(row, previous, z, tactical)
    if guard_active(row, previous):  # the anti-stalling guard always wins over a rule
        return action
    kinds = {int(k): v for k, v in row['action_types'].items()}
    alternatives = C.menu(row['legal_ids'], kinds, tactical, z, action)
    if not alternatives:
        return action
    context, actions = C.features(graph, row, z, [action] + alternatives)
    picked = apply(rule, context, actions, [action] + alternatives)
    return action if picked is None else picked


def main():
    rule = validate(C.load(os.environ['RULE_FILE']))
    side = int(os.environ['RULE_SIDE'])

    def greedy(row, previous, z, tactical):
        if row['side'] != side:
            return _greedy(row, previous, z, tactical)
        return choose(rule, row, previous, z, tactical, _local.graph)

    exam_dual.tactics, exam_dual.greedy = tactics, greedy
    exam_dual.main()


if __name__ == '__main__':
    main()
