"""Deterministic stratified selection, never inspect rollout outcomes."""
import random


def pick_roots(rows, seed):
    rng = random.Random(seed)
    selected = []
    missing = []
    for side in (0, 1):
        used = set()
        eligible = [r for r in rows if r['side'] == side and
                    len(set(r['action_types'].values())) >= 2 and
                    any(k in (3, 4) for k in r['action_types'].values())]
        for mode in ('opening', 'shoot', 'later'):
            pool = [r for r in eligible if r['turn'] not in used and
                    (mode == 'opening' or
                     mode == 'shoot' and 4 in r['action_types'].values() or
                     mode == 'later' and r['round'] >= 2)]
            if not pool:
                missing.append({'side': side, 'mode': mode})
                continue
            r = pool[0] if mode == 'opening' else rng.choice(pool)
            used.add(r['turn'])
            actions = [r['chosen']]
            for k in (3, 4, 2, 0, 1):
                candidates = sorted(a for a in r['legal_ids'] if a not in actions and
                                    r['action_types'][str(a)] == k)
                if candidates:
                    actions.append(rng.choice(candidates))
            selected.append(dict(turn=r['turn'], side=side, mode=mode,
                                 baseline_action=r['chosen'], actions=actions))
    return selected, missing
