#!/usr/bin/env python3
"""Seal both sides' observable tactical/plan state at a native root."""
from copy import deepcopy
from import_human041 import need,encoded,digest
from ranged005_pair import memory
from sfguard002_policy import Unified
def pack_state(names,enabled,n):
    need(n['step']>1 and n['history_count']==n['step']-1,'midbattle history')
    need(set(n['memory_before'])==set(n['plan_before'])=={'0','1'},'two-sided state')
    return dict(schema=1,names=list(names),enabled=list(enabled),step=n['step'],
        side=n['side'],actor=n['actor'],round=n['round'],serial=n['serial'],
        request_sha256=n['request_sha256'],graph_sha256=n['graph_sha256'],
        history_count=n['history_count'],tactic_memory=deepcopy(n['memory_before']),
        plan_memory=deepcopy(n['plan_before']),reference_note_sha256=digest(encoded(n)))
def restore_state(v):
    need(v['schema']==1 and len(v['names'])==len(v['enabled'])==2,'policy state schema')
    need(v['enabled']==[x=='safe' for x in v['names']],'policy enablement')
    need(set(v['tactic_memory'])==set(v['plan_memory'])=={'0','1'},'both sides present')
    u=Unified(v['names'],v['enabled'],deepcopy(v['tactic_memory']))
    u.plans=deepcopy(v['plan_memory'])
    need(memory(u.p)==v['tactic_memory'] and u.plans==v['plan_memory'],'state roundtrip')
    return u
def select_roots(sources):
    """Two per side per category, favor different trajectories and early rounds.
    Selection uses pre-action observations and actual action kind, never terminal
    metrics. The source battle is a discovery trajectory, not an exam."""
    picks=[];used=set();usage={k:0 for k in sources}
    for category in ('early_shot','active_plan','no_plan'):
        for side in (0,1):
            for _ in range(2):
                pool=[]
                for name,notes in sources.items():
                    for n in notes[1:-1]:
                        if n['side']!=side or n['graph_sha256'] in used:continue
                        plans=n['plan_before'];active=plans[str(side)]
                        ok=(n['round']<=3 and n['action']['type']==4) if category=='early_shot' else (
                            active is not None and active['round']==n['round']) if category=='active_plan' else (
                            n['round']>=2 and all(x is None for x in plans.values()))
                        if not ok:continue
                        priority=0 if category=='early_shot' and name=='ranged-safe' and side==1 else 1
                        pool.append((usage[name],priority,n['round'],n['step'],name,n))
                need(bool(pool),'insufficient roots '+category+' side '+str(side))
                _,_,_,_,name,n=min(pool,key=lambda x:x[:5]);used.add(n['graph_sha256']);usage[name]+=1
                picks.append(dict(id=f"root-{len(picks)+1:02d}",source=name,step=n['step'],side=side,
                    round=n['round'],actor=n['actor'],category=category,request_sha256=n['request_sha256'],
                    graph_sha256=n['graph_sha256']))
    need(len(picks)==12 and len({p['source'] for p in picks})>=3,'root diversity')
    return picks
