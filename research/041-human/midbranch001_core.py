#!/usr/bin/env python3
"""MIDBRANCH001 pure logic: alternative menu and one forced decision. No engine."""
from copy import deepcopy
from ranged005_pair import memory,restore_pair,force
from ranged002_state import category
from ranged001_policy import need
WAIT,DEFEND,MOVE,MELEE,SHOOT=range(5)

def alternatives(chosen,ids,actions,z,limit):
    """Outcome-independent menu around a shot, wait, defend or move.
    Melee decisions are left alone in this first version."""
    a0=actions[str(chosen)]
    if a0['type']==MELEE:return []
    pos={a:i for i,a in enumerate(ids)}
    gain=lambda a:(-float(z[pos[a]][8]),float(z[pos[a]][9]),a)
    safe=lambda a:(float(z[pos[a]][9]),-float(z[pos[a]][8]),a)
    def of(k):return [a for a in ids if a!=chosen and actions[str(a)]['type']==k]
    out=[]
    def add(pool,role,key=gain):
        pool=[a for a in pool if a not in {x['action'] for x in out}]
        if pool and len(out)<limit:out.append(dict(action=min(pool,key=key),role=role))
    if a0['type']==SHOOT:
        add(of(WAIT),'wait');add(of(DEFEND),'defend')
        for target in sorted({actions[str(a)]['target'] for a in of(SHOOT)}-{a0['target']}):
            add([a for a in of(SHOOT) if actions[str(a)]['target']==target],'shoot_'+target)
    else:
        add(of(WAIT),'wait');add(of(DEFEND),'defend')
        add(of(MOVE),'move_forecast');add(of(MOVE),'move_safe',safe)
    return out

def forced_choose(core,row,hist,z,t,facts,d,base,aid):
    """Play `aid` instead of the policy's choice. Both tactic memories observe the
    action actually played; a plan created by the rejected choice is discarded."""
    pre=memory(core.p);old=deepcopy(core.plans);s=row['side'];key=str(s)
    ids=row['legal_ids'];need(aid in ids,'forced action not legal')
    pair=restore_pair(core.p.names,pre)
    natural=pair.choose(row,hist,z,t,facts,d,base)
    a=facts['actions'][str(aid)];i=ids.index(aid)
    if natural['chosen']==aid:
        note=natural;natural_action=aid;natural_reason=natural['reason']
    elif category(natural) is not None:
        pair,note=force(core.p,pre,natural,row,hist,z,t,facts,d,aid)
        natural_action=note['natural_action'];natural_reason=note['natural_reason']
    else:
        # Uncategorized choice: re-evaluate from pre-decision memory with a
        # one-action menu, same mechanism as ranged005_pair.force.
        pair=restore_pair(core.p.names,pre)
        small=dict(row,legal_ids=[aid],action_types={str(aid):a['type']})
        note=pair.sides[s].choose(small,hist,z[i:i+1],t[i:i+1],dict(facts,actions={str(aid):a}),d,aid)
        need(note['chosen']==aid and note['action']==a,'singleton policy mismatch')
        seen=pair.sides[1-s].choose(row,hist,z,t,facts,d,aid)
        need(seen['chosen']==aid,'observer changed forced action')
        natural_action=natural['chosen'];natural_reason=natural['reason']
        note.update(policies=list(pair.names),policy=pair.names[s],observer_reason=seen['reason'],
                    memory=memory(pair),reason='forced_ordinary')
    core.p=pair
    plan=old[key]
    core.plans[key]=plan if plan is not None and plan['round']==row['round'] else None
    note.update(natural_action=natural_action,natural_reason=natural_reason,forced=True,
        plan_event=None,plan_override=False,plan_before=old,plan_after=deepcopy(core.plans),
        memory_before=pre,night_mode=core.modes[s],plan_cancelled=None,guard_veto=None)
    return note
