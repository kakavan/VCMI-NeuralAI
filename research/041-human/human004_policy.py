#!/usr/bin/env python3
"""H2.1: conservative observed-state melee coordination over an unchanged policy.
Potential future footprints are estimates, never engine-certified future legal moves.
No seed, source/root ID, opponent policy identity, or future outcome is an input.
"""
from ranged001_policy import need,stack_map,slot,side,hp,depth,gap
from ranged004_pair import Pair
from ranged005_pair import memory,restore_pair
from copy import deepcopy
PROTECTED={1,4,6} # keep shooter/archangel priorities untouched in this stage
OLD=('base','raid','ranged','team')
NEW='h2'
def base_name(n):return 'ranged' if n==NEW else n
def damage_proxy(v):return v['Qty']*(v['Dmg (min)']+v['Dmg (max)'])/2
def head(v,s):return max(v) if s==0 else min(v)

def footprints(ally,target,occupied,d,s):
    """Static occupancy + distance only, not a pathfinder or exact legality.
    Respect double width, row edges, target adjacency and occupied cells.
    Only the current actor's already observed legal action is executable.
    """
    wide=len(ally['hexes'])==2
    start=head(ally['hexes'],s);blocked=occupied-set(ally['hexes'])
    out=[]
    for h in range(165):
        tail=h-1 if s==0 else h+1
        if wide and not (0<=tail<165 and tail//15==h//15):continue
        pos=(tail,h) if wide else (h,)
        pos=tuple(sorted(pos))
        if set(pos)&blocked or int(d[start][h])>ally['Speed']:continue
        if gap(pos,target['hexes'],d)!=1:continue
        out.append(pos)
    return out

def allocate(pools,limit=2):
    """Find up to two distinct allies with disjoint static candidate footprints.
    Deterministic maximum-size matching for this bounded pilot.
    """
    best=[]
    for i,(k,ps) in enumerate(pools):
        if ps and not best:best=[(k,ps[0])]
        for p in ps:
            for l,qs in pools[i+1:]:
                for q in qs:
                    if not set(p)&set(q):
                        return [(k,p),(l,q)]
    return best

def plan_candidate(row,facts,z,t,d,natural,guarded):
    stacks=stack_map(facts);s=row['side'];actor=facts['actor'];v=stacks[actor]
    if slot(actor) in PROTECTED:return None
    ids=row['legal_ids'];actions=facts['actions'];i={a:n for n,a in enumerate(ids)}
    allies=sorted([w for k,w in stacks.items() if side(k)==s and k!=actor and slot(k) not in PROTECTED
        and 'A' in w['State'] and type(w['Queue']) is int and w['Queue']>v['Queue']],
        key=lambda w:(w['Queue'],w['id']))
    if len(allies)<2:return None
    occupied=set().union(*(set(w['hexes']) for w in stacks.values()))
    best=None
    for a in ids:
        act=actions[str(a)]
        if act['type']!=3 or not act['end_hexes']:continue
        target=stacks[act['target']]
        if not target['can_retaliate'] or target['unlimited_retaliation']:continue
        # A crude damage proxy is NOT a certified bound; avoid deliberately
        # selecting a nearly dead bait in this first conservative stage.
        if hp(v)<=damage_proxy(target):continue
        if guarded and (depth(act['end_hexes'],s)>5 or depth(target['hexes'],s)>5):continue
        occ=(occupied-set(v['hexes']))|set(act['end_hexes'])
        pools=[(w['id'],footprints(w,target,occ,d,s)) for w in allies]
        assignment=allocate(pools)
        if len(assignment)<2:continue
        # Rank threat of spent retaliation and nearby support, then short
        # current displacement and unchanged frozen B forecast. No tuning
        # on HUMAN003 terminal outcomes, no absolute root/target IDs.
        score=(damage_proxy(target),sum(damage_proxy(stacks[k]) for k,_ in assignment),
            -gap(v['hexes'],act['end_hexes'],d),-float(t[i[a]][5])-float(t[i[a]][6]),
            float(z[i[a]][8]),-float(z[i[a]][9]),-a)
        if best is None or score>best[0]:
            best=(score,dict(action=a,target=target['id'],actor=actor,round=row['round'],
                assignment=[dict(actor=k,hexes=list(p)) for k,p in assignment],
                estimated_candidate_counts={k:len(ps) for k,ps in pools},
                actor_hp=hp(v),target_damage_proxy=damage_proxy(target),
                endpoint=act['end_hexes'],score=list(score)))
    return best[1] if best else None

class Unified:
    """Independent per-side plans; normal tactics always own raid/return/shooter memory."""
    def __init__(self,names,enabled,state=None):
        self.names=tuple(names);self.enabled=tuple(enabled)
        bnames=tuple(base_name(n) for n in names)
        self.p=Pair(*bnames) if state is None else restore_pair(bnames,state)
        self.plans={'0':None,'1':None}
    def choose(self,row,hist,z,t,facts,d,base):
        s=row['side'];key=str(s);pre=memory(self.p);oldplans=deepcopy(self.plans)
        natural=self.p.choose(row,hist,z,t,facts,d,base)
        chosen=natural['chosen'];reason=None;created=None
        stacks=stack_map(facts);plan=self.plans[key]
        if plan is not None and plan['round']!=row['round']:
            self.plans[key]=None;plan=None
        # Preserve the older tactic whenever it is waiting/raiding/returning,
        # shooting or arranging the screen. In ranged defense a coordinated
        # override is confined to local interception; after ammo is gone,
        # ordinary B choices may be supplemented. No new WAIT logic yet.
        allowed=(self.p.names[s]=='base' or natural['reason'] in ('no_own_ammo_release','guard_intercept'))
        guarded=natural['reason']=='guard_intercept'
        active=self.enabled[s] and allowed and slot(facts['actor']) not in PROTECTED and row['round']<18
        ids=row['legal_ids'];actions=facts['actions'];idx={a:i for i,a in enumerate(ids)}
        if active and plan is not None:
            v=stacks.get(plan['target'])
            if v is not None and not v['can_retaliate'] and not v['unlimited_retaliation'] and facts['actor']!=plan['actor']:
                pool=[a for a in ids if actions[str(a)]['type']==3 and actions[str(a)]['target']==plan['target']
                      and (not guarded or (depth(actions[str(a)]['end_hexes'],s)<=5 and depth(v['hexes'],s)<=5))]
                if pool:
                    if chosen not in pool:
                        chosen=min(pool,key=lambda a:(-float(z[idx[a]][8]),float(z[idx[a]][9]),a))
                    reason='h2_followup'
        elif active and plan is None:
            created=plan_candidate(row,facts,z,t,d,natural,guarded)
            if created:
                self.plans[key]=created;chosen=created['action'];reason='h2_start'
        # Non-archangel plan actions cannot change RANGED wait/pending.
        # Re-evaluate the actual move on a singleton from BOTH pre-memories
        # rather than transporting the rejected natural decision.
        note=natural
        if chosen!=natural['chosen']:
            self.p=restore_pair(self.p.names,pre)
            a=actions[str(chosen)];i=idx[chosen]
            small=dict(row,legal_ids=[chosen],action_types={str(chosen):a['type']})
            fs=dict(facts,actions={str(chosen):a})
            note=self.p.sides[s].choose(small,hist,z[i:i+1],t[i:i+1],fs,d,chosen)
            need(note['chosen']==chosen and note['action']==a,'actual plan action')
            seen=self.p.sides[1-s].choose(row,hist,z,t,facts,d,chosen)
            need(seen['chosen']==chosen,'observer must see actual action')
            # TEAM observer may record a different pursuit because the target
            # changed. Do NOT require rejected-action observer-memory equality.
            state=memory(self.p)
            need(state[key]==natural['memory'][key],'unexpected acting RANGED memory change')
            note.update(policies=list(self.p.names),policy=self.p.names[s],
                observer_reason=seen['reason'],memory=state)
        if reason:note.update(reason=reason,baseline=base,override=chosen!=base)
        note.update(policy=self.names[s],policies=list(self.names),natural_action=natural['chosen'],
            natural_reason=natural['reason'],plan_event=reason,plan_override=chosen!=natural['chosen'],
            plan_before=oldplans,plan_after=deepcopy(self.plans),memory_before=pre)
        return note
