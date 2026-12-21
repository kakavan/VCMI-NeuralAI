"""T04: explicit occupancy-based shielding hypothesis, not a simulator of enemy moves."""
from collections import defaultdict, deque
from tactical_policy028 import edges, choose
from opening_policy027 import choose as tie_choice
POLICIES=("retaliation_aware","guard_approach")
ENEMIES=(25,50)
SEEDS=tuple(range(275101,275105))
TOTAL=4+4*len(ENEMIES)*len(SEEDS)*len(POLICIES)

def distance(adj,start,goals,occupied):
    if start in goals:return 0
    q=deque([(start,0)])
    seen=set(occupied)|{start}
    while q:
        u,d=q.popleft()
        for v in adj.get(u,()):
            if v in seen:continue
            if v in goals:return d+1
            seen.add(v)
            q.append((v,d+1))
    return len(adj)+1

def guard_scores(obs,ids,kind):
    # The hypothesis is restricted to moves/defend when no attack is legal.
    if any(kind[a] in (3,4) for a in ids):return {}
    moves=[a for a in ids if kind[a] in (1,2)]
    if not any(kind[a]==2 for a in moves):return {}
    owners=defaultdict(set)
    for a,u,_ in edges(obs,("Action","By","Unit")):
        if a in moves:owners[a].add(u)
    if not all(len(owners[a])==1 for a in moves):raise ValueError("ambiguous action owner")
    actors=set.union(*(owners[a] for a in moves))
    if len(actors)!=1:raise ValueError("multiple active owners")
    actor=next(iter(actors))
    side={}
    for p,u,_ in edges(obs,("Player","Owns","Unit")):
        if u in side and side[u]!=p:raise ValueError("ambiguous unit side")
        side[u]=p
    occ=defaultdict(set)
    for u,h,_ in edges(obs,("Unit","Occupies","Hex")):occ[u].add(h)
    if actor not in side or len(occ[actor])!=1:return {}
    friends={u for u in occ if side[u]==side[actor]}
    enemies={u for u in occ if side[u]!=side[actor]}
    shooters={u for u,v,_ in edges(obs,("Unit","ShootDmg","Unit")) if u in friends and v in enemies}
    # Single shooter, single walking opponent in this controlled lesson.
    if len(shooters)!=1 or actor in shooters or len(enemies)!=1:return {}
    shooter=next(iter(shooters))
    enemy=next(iter(enemies))
    if len(occ[shooter])!=1 or len(occ[enemy])!=1:return {}
    adj=defaultdict(set)
    for u,v,_ in edges(obs,("Hex","Adjacent","Hex")):
        adj[u].add(v)
        adj[v].add(u)
    source=next(iter(occ[enemy]))
    goals=set(adj[next(iter(occ[shooter]))])
    fixed=set().union(*(h for u,h in occ.items() if u!=actor))
    ends=defaultdict(set)
    for a,h,_ in edges(obs,("Action","EndsAt","Hex")):
        if a in moves:ends[a].add(h)
    if any(len(ends[a])!=1 for a in moves):return {}
    def score(h):
        blocked=(fixed|{h})-{source}
        return distance(adj,source,goals-blocked,blocked)
    current=score(next(iter(occ[actor])))
    result={a:score(next(iter(ends[a]))) for a in moves}
    result.update({a:current for a in ids if kind[a]==0})
    return result

def decide(obs,ids,kind,policy,seed,step):
    if policy not in POLICIES:raise ValueError("policy")
    base=choose(obs,ids,kind,"retaliation_aware",seed,step)
    if policy=="retaliation_aware":return base,False,0
    s=guard_scores(obs,ids,kind)
    if not s:return base,False,0
    if base not in s:raise ValueError("baseline action absent")
    # WAIT has its own future turn effect; never replace it on a tie.
    best=max(s[a] for a in s if kind[a] in (1,2))
    if best<=s[base]:return base,True,0
    tied=[a for a in s if kind[a] in (1,2) and s[a]==best]
    a=tie_choice(tied,{a:kind[a] for a in tied},"attack_first",seed,step)
    return a,True,best-s[base]
