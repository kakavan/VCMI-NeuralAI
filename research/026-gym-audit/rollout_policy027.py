"""027B: continuation policies; no engine RNG changes."""
import random

POLICIES=("uniform","attack_first")
SEEDS=tuple(range(88001,88009))

def choose(ids,kind,policy,seed,step):
    if policy not in POLICIES or seed not in SEEDS or step<=11:
        raise ValueError("invalid continuation parameters")
    ids=sorted(int(i) for i in ids)
    if not ids or len(ids)!=len(set(ids)) or set(ids)!=set(kind):
        raise ValueError("invalid legal set")
    if policy=="attack_first":
        attacks=[i for i in ids if kind[i] in (3,4)]
        ids=attacks or ids
    # Matched policy randomness at each decision index; not a new game RNG seed.
    u=random.Random(seed*1000003+step).random()
    return ids[min(int(u*len(ids)),len(ids)-1)]
