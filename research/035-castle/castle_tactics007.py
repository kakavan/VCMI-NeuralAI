"""Pre-action tactical proxies from the pinned V15 graph; no outcome inputs."""
from collections import defaultdict, deque
from functools import lru_cache
import numpy as np

NAMES=('destination_known','nearest_enemy','closing_distance','near_allies','near_ally_value',
       'melee_threat_value','shoot_threat_value','shooter_free_approaches','shooter_cover_gain',
       'shooter_enemy_contact','enemy_shooter_blocks','target_value','cheap_attacker_ratio',
       'potential_followup_allies','followup_acts_after_actor','actor_acts_twice_before_enemy',
       'friendly_singleton_present','wait_tempo','move_distance')
INDEX={k:i for i,k in enumerate(NAMES)}


def require(ok,msg):
    if not ok: raise ValueError(msg)


def edges(g,key):
    e=g['edges'].get(str(key),{'index':[[],[]],'attrs':[]})
    a,b=e['index'];v=e['attrs'];require(len(a)==len(b)==len(v),'tactical edge shape')
    return list(zip(a,b,v))


@lru_cache(maxsize=4)
def geometry(pairs):
    adj=[set() for _ in range(165)]
    for a,b in pairs:
        require(0<=a<165 and 0<=b<165 and a!=b,'hex edge')
        adj[a].add(b);adj[b].add(a)
    dist=np.full((165,165),999,dtype=np.int16)
    for a in range(165):
        dist[a,a]=0;q=deque([a])
        while q:
            u=q.popleft()
            for v in adj[u]:
                if dist[a,v]==999:dist[a,v]=dist[a,u]+1;q.append(v)
    require(int(dist.max())<999,'disconnected hex geometry')
    return adj,dist


def tactics(g,row):
    ids=row['legal_ids'];kind={int(k):v for k,v in row['action_types'].items()}
    require(ids==g['active_action_ids'] and ids and len(ids)==len(set(ids)) and set(ids)==set(kind),'tactical legal IDs')
    u=np.asarray(g['nodes']['Unit'],dtype=np.float32);require(u.ndim==2 and u.shape[1]==35,'unit shape')
    active=np.flatnonzero(u[:,3]==1);require(len(active)==1,'active unit');actor=int(active[0])
    friends={i for i in range(len(u)) if u[i,4]==0};foes={i for i in range(len(u)) if u[i,4]==1}
    require(actor in friends and foes and len(friends|foes)==len(u),'unit perspective')
    pos=defaultdict(set)
    for a,h,_ in edges(g,('Unit','Occupies','Hex')):pos[a].add(h)
    require(all(pos[i] and all(0<=h<165 for h in pos[i]) for i in friends|foes),'unit positions')
    adj,dist=geometry(tuple(sorted((a,b) for a,b,_ in edges(g,('Hex','Adjacent','Hex')))))
    def gap(a,b):return min(int(dist[h,k]) for h in a for k in b)
    old=pos[actor];enemy_hex=set().union(*(pos[i] for i in foes));old_gap=gap(old,enemy_hex)
    ends=defaultdict(set);targets={};blocks=defaultdict(set);melee=defaultdict(set);shoot=defaultdict(set)
    for a,h,_ in edges(g,('Action','EndsAt','Hex')):
        if a in kind:ends[a].add(h)
    for name in ('IsMeleedBy','IsShotBy'):
        for v,a,attrs in edges(g,('Unit',name,'Action')):
            if a in kind and list(attrs)==[0.,1.]:
                require(a not in targets and v in foes,'primary target');targets[a]=v
    for a,v,_ in edges(g,('Action','Blocks','Unit')):
        if a in kind and v in foes:blocks[a].add(v)
    for name,dest in (('BecomesMeleeThreatAfter',melee),('BecomesShootThreatAfter',shoot)):
        for v,a,_ in edges(g,('Unit',name,'Action')):
            if a in kind and v in foes:dest[a].add(v)
    attacks=defaultdict(set)
    for name in ('MeleeDmg','ShootDmg'):
        for a,b,v in edges(g,('Unit',name,'Unit')):
            if a in friends and b in foes and len(v)==5 and v[2]<0:attacks[b].add(a)
    order={(a,b):float(v[0]) for a,b,v in edges(g,('Unit','ActsBefore','Unit')) if len(v)==1}
    shooters={i for i in friends if u[i,1]>0}
    def cover(new):
        positions={i:(new if i==actor else pos[i]) for i in friends}
        occupied=set().union(*positions.values(),enemy_hex)
        free=contact=0
        for i in shooters:
            ring=set().union(*(adj[h] for h in positions[i]))-positions[i]
            free+=len(ring-occupied);contact+=len(ring&enemy_hex)
        return free,contact
    old_free,_=cover(old);rows=[];den=max(1,len(friends)-1)
    singleton=any(q==1 for q in row['slots']['Qty'][row['side']][:7])
    for a in ids:
        known=kind[a] in (2,3) and bool(ends[a]);new=ends[a] if known else old
        require(all(0<=h<165 for h in new),'destination index')
        near={i for i in friends-{actor} if gap(new,pos[i])<=3};ng=gap(new,enemy_hex)
        free,contact=cover(new);target=targets.get(a);others=attacks[target]-{actor}
        value=float(u[target,0]) if target is not None else 0.
        ratio=float(u[actor,0])/(float(u[actor,0])+value+1e-8) if target is not None else 0.
        twice=sum(order.get((actor,i),0.)>=.999 for i in foes)/len(foes)
        rows.append([float(known),ng/25,(old_gap-ng)/25,len(near)/den,sum(float(u[i,0]) for i in near),
                     sum(float(u[i,0]) for i in melee[a]),sum(float(u[i,0]) for i in shoot[a]),free/(6*max(1,len(shooters))),
                     (old_free-free)/(6*max(1,len(shooters))),contact/(6*max(1,len(shooters))),len(blocks[a])/len(foes),
                     value,ratio,len(others)/den,sum(order.get((actor,i),0.)>0 for i in others)/den,twice,
                     float(singleton),float(kind[a]==0)*twice,gap(old,new)/25])
    z=np.asarray(rows,dtype=np.float32);require(z.shape==(len(ids),len(NAMES)) and np.isfinite(z).all(),'tactical features');return z


def choose_progress(ids,kind,tactical,scores):
    attacks=[i for i,a in enumerate(ids) if kind[a] in (3,4)]
    moves=[i for i,a in enumerate(ids) if kind[a]==2]
    if attacks:return ids[max(attacks,key=lambda i:(float(scores[i,8]),-float(scores[i,9]),-ids[i]))]
    if moves:return ids[max(moves,key=lambda i:(float(tactical[i,INDEX['closing_distance']]),float(scores[i,8]),-float(scores[i,9]),-ids[i]))]
    return None
