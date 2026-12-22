"""G002E direct pre-action features, no continuation outcome inputs."""
import math
from tactical_policy028 import features
DAMAGE=("attacker_self_hp","attacker_bf_hp","defender_self_hp","defender_bf_hp","net_value")
RELATIONS=tuple(("Unit",x,"Action") for x in ("BecomesMeleeThreatAfter","BecomesShootThreatAfter","BecomesMeleeTargetAfter","BecomesShootTargetAfter"))
NAMES=("exchange_available",)+DAMAGE+tuple(x+s for _,x,_ in RELATIONS for s in ("_present","_count_rel"))
WIDTH=len(NAMES)
VARIANTS=("A","A0","B","C","D")

def require(ok,msg):
    if not ok:raise ValueError(msg)

def action_features(g,kind):
    ids=g["active_action_ids"]
    require(ids and len(ids)==len(set(ids)) and set(ids)==set(kind),"legal action set")
    require(all(type(a) is int and 0<=a<len(g["nodes"]["Action"]) and kind[a] in range(5) for a in ids),"action schema")
    n=len(g["nodes"]["Unit"])
    require(n>0,"empty unit set")
    ex=features(g,ids,kind)
    require(set(ex)=={a for a in ids if kind[a] in (3,4)},"exchange coverage")
    rels=[]
    for key in RELATIONS:
        rel=g["edges"].get(str(key))
        sets={a:set() for a in ids}
        if rel is not None:
            src,dst=rel["index"]
            require(len(src)==len(dst)==len(rel["attrs"]),"relation shape")
            for u,a in zip(src,dst):
                require(type(u) is int and 0<=u<n and type(a) is int and 0<=a<len(g["nodes"]["Action"]),"relation index")
                if a in sets:sets[a].add(u)
        rels.append((rel is not None,sets))
    result=[]
    for a in ids:
        x=ex.get(a)
        row=[1.0]+[x[k]/1000 for k in DAMAGE] if x is not None else [0.0]*6
        for present,sets in rels:row.extend((float(present),len(sets[a])/n))
        require(len(row)==WIDTH and all(math.isfinite(v) for v in row),"feature finite")
        result.append(row)
    return result

def masked(rows,variant):
    require(variant in VARIANTS and all(len(r)==WIDTH for r in rows),"variant/width")
    return [[v if ((i<6 and variant in ("B","D")) or (i>=6 and variant in ("C","D"))) else 0.0
             for i,v in enumerate(r)] for r in rows]
