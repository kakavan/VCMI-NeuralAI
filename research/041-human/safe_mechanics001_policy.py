#!/usr/bin/env python3
"""H2.1: conservative observed-state melee coordination over an unchanged policy.
Potential future footprints are estimates, never engine-certified future legal moves.
No seed, source/root ID, opponent policy identity, or future outcome is an input.
"""
from ranged001_policy import need,stack_map,slot,side,hp,depth,gap
from ranged004_pair import Pair
from ranged005_pair import memory,restore_pair
from copy import deepcopy
from safe_mechanics001_guard import assess_guard
PROTECTED={1,4,6} # keep shooter/archangel priorities untouched in this stage
OLD=('base','raid','ranged','team')
NEW='h2'
MODES={'h2':'sf','sf':'sf','s':'s','f':'f','g':'g','safe':'safe','mech':'mech'}
def base_name(n):return 'ranged' if n in MODES else n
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

def plan_candidate(row,facts,z,t,d,natural,guarded,restrict=None,consistent=False):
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
        if restrict is not None and a!=restrict:continue
        act=actions[str(a)]
        if act['type']!=3 or not act['end_hexes']:continue
        target=stacks[act['target']]
        if not target['can_retaliate'] or target['unlimited_retaliation']:continue
        # A crude damage proxy is NOT a certified bound; avoid deliberately
        # selecting a nearly dead bait in this first conservative stage.
        if hp(v)<=damage_proxy(target):continue
        if guarded and (depth(act['end_hexes'],s)>5 or depth(target['hexes'],s)>5):continue
        occ=(occupied-set(v['hexes']))|set(act['end_hexes'])
        pools=[(w['id'],[p for p in footprints(w,target,occ,d,s) if not (consistent and guarded) or depth(p,s)<=5]) for w in allies]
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

def protect_intercept(stacks,side_id,natural,proposed,d):
    """Same-footprint target arbitration; geometric threat envelope only."""
    if natural['type']!=3 or proposed['type']!=3 or natural['target']==proposed['target']:return None
    if not natural['end_hexes'] or sorted(natural['end_hexes'])!=sorted(proposed['end_hexes']):return None
    x=stacks.get(natural['target']);y=stacks.get(proposed['target'])
    if x is None or y is None or x['Speed']<=y['Speed']:return None
    shooters=[]
    for k,v in stacks.items():
        if side(k)!=side_id or slot(k) not in (1,4) or (v['Shots'] or 0)<=0:continue
        distance=gap(x['hexes'],v['hexes'],d)
        if distance<=x['Speed']+1:
            shooters.append(dict(id=k,distance=distance,shots=v['Shots']))
    if not shooters:return None
    return dict(natural_target=x['id'],planned_target=y['id'],natural_speed=x['Speed'],planned_speed=y['Speed'],
                endpoint=natural['end_hexes'],at_risk_shooters=shooters,reach='static_gap_le_speed_plus_one')

class Unified:
    """Independent per-side plans; normal tactics always own raid/return/shooter memory."""
    def __init__(self,names,enabled,state=None):
        self.names=tuple(names);self.enabled=tuple(enabled)
        bnames=tuple(base_name(n) for n in names)
        self.p=Pair(*bnames) if state is None else restore_pair(bnames,state)
        self.plans={'0':None,'1':None}
        self.modes=tuple(MODES.get(n,'sf') for n in names)
    def choose(self,row,hist,z,t,facts,d,base):
        s=row['side'];key=str(s);pre=memory(self.p);oldplans=deepcopy(self.plans)
        natural=self.p.choose(row,hist,z,t,facts,d,base)
        chosen=natural['chosen'];reason=None;created=None
        stacks=stack_map(facts);plan=self.plans[key];mode=self.modes[s];cancelled=None;veto=None;mechanics=None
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
        if mode=='g' and self.enabled[s] and plan is not None:
            v=stacks.get(plan['target'])
            assigned={x['actor'] for x in plan['assignment']}
            remaining=[w for k,w in stacks.items() if k in assigned and 'A' in w['State'] and isinstance(w['Queue'],int)]
            # A static reach test can only invalidate this conservative proxy,
            # not prove that the engine will offer a future action.
            occ=set().union(*(set(w['hexes']) for w in stacks.values()))
            possible=v is not None and any(
                any(not guarded or depth(p,s)<=5 for p in footprints(w,v,occ,d,s))
                for w in remaining)
            if v is None or v['unlimited_retaliation'] or v['can_retaliate'] or not possible:
                cancelled='target_dead_or_retaliation_or_no_projected_assignee'
                self.plans[key]=None;plan=None
        if active and plan is not None and mode!='s':
            v=stacks.get(plan['target'])
            if v is not None and not v['can_retaliate'] and not v['unlimited_retaliation'] and facts['actor']!=plan['actor']:
                pool=[a for a in ids if actions[str(a)]['type']==3 and actions[str(a)]['target']==plan['target']
                      and (not guarded or (depth(actions[str(a)]['end_hexes'],s)<=5 and depth(v['hexes'],s)<=5))]
                if mode=='g':
                    assigned=next((x for x in plan['assignment'] if x['actor']==facts['actor']),None)
                    if assigned is None:pool=[]
                    else:
                        exact=[a for a in pool if actions[str(a)]['end_hexes']==assigned['hexes']]
                        if exact:pool=exact
                if pool:
                    if chosen not in pool:
                        chosen=min(pool,key=lambda a:(-float(z[idx[a]][8]),float(z[idx[a]][9]),a))
                    reason='h2_followup'
        elif active and plan is None:
            created=plan_candidate(row,facts,z,t,d,natural,guarded,restrict=chosen if mode=='f' else None,consistent=mode=='g')
            if created:
                self.plans[key]=created;chosen=created['action'];reason='h2_start'
        if mode in ('safe','mech') and guarded and reason=='h2_followup' and chosen!=natural['chosen']:
            veto=protect_intercept(stacks,s,natural['action'],actions[str(chosen)],d)
            if mode=='mech' and veto is None:
                mechanics=assess_guard(row,facts,natural['action'],actions[str(chosen)],d)
                mechanics.update(proposed_action=chosen,natural_action=natural['chosen'])
                if mechanics['veto']:veto=dict(mechanics)
            if veto is not None:
                veto.update(rejected_action=chosen,retained_action=natural['chosen'])
                chosen=natural['chosen'];reason=None
                # Preserve the remaining plan. This veto applies only to
                # this particular followup, not to the start or other allies.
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
            plan_before=oldplans,plan_after=deepcopy(self.plans),memory_before=pre,night_mode=mode,plan_cancelled=cancelled,guard_veto=veto,mechanics_check=mechanics)
        return note
