"""Extend the successful 003b selector with attack-free movement positions."""
import random
from castle_collect003b import pick_roots as original


def pick_roots(rows, seed):
    selected, missing = original(rows, seed)
    rng = random.Random(seed ^ 0xCA57004)
    for side in (0, 1):
        used = {r['turn'] for r in selected}
        pool = [r for r in rows if r['side']==side and r['turn'] not in used
                and 2 in r['action_types'].values()
                and not any(k in (3,4) for k in r['action_types'].values())
                and len(set(r['action_types'].values()))>=2]
        if not pool:
            missing.append({'side':side,'mode':'movement'})
            continue
        r=rng.choice(pool); actions=[r['chosen']]
        for k in (2,2,0,1):
            candidates=sorted(a for a in r['legal_ids'] if a not in actions and r['action_types'][str(a)]==k)
            if candidates: actions.append(rng.choice(candidates))
        selected.append(dict(turn=r['turn'],side=side,mode='movement',baseline_action=r['chosen'],actions=actions))
    return selected, missing
