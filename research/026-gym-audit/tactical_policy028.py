"""028A: fixed, transparent primary-target scoring using pinned V15 features."""
import math
from collections import defaultdict
from opening_policy027 import choose as baseline

POLICIES=("attack_first","maximum_damage","kill_priority","retaliation_aware")

def require(ok,msg):
    if not ok: raise ValueError(msg)

def edges(obs,key):
    e=obs["edges"]
    row=e[key] if key in e else e[str(key)]
    src,dst=row["index"]
    attrs=row["attrs"]
    require(len(src)==len(dst)==len(attrs),"edge length")
    return ((int(a),int(b),v) for a,b,v in zip(src,dst,attrs))

def quant(x):
    v=float(x)
    require(math.isfinite(v) and -1.00001<=v<=1.00001,"invalid normalized damage")
    q=round(v*1000)
    require(abs(v*1000-q)<0.001,"unexpected damage encoding")
    return q

def features(obs,ids,kind):
    attacks={i for i in ids if kind[i] in (3,4)}
    if not attacks: return {}
    owners=defaultdict(list)
    for a,u,_ in edges(obs,("Action","By","Unit")):
        if a in attacks: owners[a].append(u)
    unit_count=len(obs["nodes"]["Unit"])
    sides=defaultdict(list)
    for p,u,_ in edges(obs,("Player","Owns","Unit")):
        sides[u].append(p)
    targets=defaultdict(list)
    damage={}
    for k,target_edge,dmg_edge in ((3,"IsMeleedBy","MeleeDmg"),(4,"IsShotBy","ShootDmg")):
        for u,a,v in edges(obs,("Unit",target_edge,"Action")):
            if a not in attacks or kind[a]!=k: continue
            flags=tuple(float(x) for x in v)
            require(flags in ((0.,1.),(1.,0.)),"primary target encoding")
            if flags==(0.,1.): targets[a].append(u)
        for u,v,attrs in edges(obs,("Unit",dmg_edge,"Unit")):
            key=(k,u,v)
            require(key not in damage and len(attrs)==5,"damage schema")
            damage[key]=attrs
    result={}
    for a in sorted(attacks):
        require(len(owners[a])==len(targets[a])==1,"ambiguous owner/target")
        u,v=owners[a][0],targets[a][0]
        require(0<=u<unit_count and 0<=v<unit_count and u!=v,"unit index")
        require(len(sides[u])==len(sides[v])==1 and sides[u]!=sides[v],"not an enemy target")
        values=tuple(quant(x) for x in damage[(kind[a],u,v)])
        # HP differences are signed (after minus before). LIFE_DRAIN and
        # SOUL_STEAL can increase HP on either side of the simulated exchange.
        # Negation below intentionally keeps net HP loss negative for a gain.
        # Quantization, range, schema, owner and target gates remain unchanged.
        result[a]={"owner":u,"target":v,"attacker_self_hp":-values[0],"attacker_bf_hp":-values[1],
                   "defender_self_hp":-values[2],"defender_bf_hp":-values[3],"net_value":values[4]}
    return result

def choose(obs,ids,kind,policy,seed,step):
    require(policy in POLICIES,"unknown policy")
    require(bool(ids) and set(ids)==set(kind) and len(ids)==len(set(ids)),"action set")
    f=features(obs,ids,kind)
    if policy=="attack_first" or not f:
        return baseline(ids,kind,"attack_first",seed,step)
    def score(a):
        x=f[a]
        if policy=="maximum_damage": return (x["defender_bf_hp"],)
        if policy=="kill_priority":
            # 1000 permille depletion is a proxy, not a guaranteed kill.
            return (int(x["defender_self_hp"]==1000),x["defender_self_hp"],x["defender_bf_hp"])
        return (x["net_value"],x["defender_bf_hp"])
    best=max(map(score,f))
    tied=[a for a in f if score(a)==best]
    return baseline(tied,{a:kind[a] for a in tied},"attack_first",seed,step)
