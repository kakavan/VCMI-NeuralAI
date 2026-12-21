"""027C opening policies. No access to future outcomes or hidden state."""
import random

POLICIES=("uniform","attack_first")

def choose(ids,kind,policy,seed,step):
    ids=sorted(int(i) for i in ids)
    if not ids or len(ids)!=len(set(ids)) or set(ids)!=set(kind):
        raise ValueError("invalid action set")
    if policy not in POLICIES or step<1:
        raise ValueError("invalid policy or step")
    if policy=="attack_first":
        ids=[i for i in ids if kind[i] in (3,4)] or ids
    u=random.Random(seed*1000003+step).random()
    return ids[min(int(u*len(ids)),len(ids)-1)]
