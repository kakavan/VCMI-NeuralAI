#!/usr/bin/env python3
"""R30.2 human-play experimental hybrid; only defender's observed decisions.
RANGED Strategy does not track opponent-specific pursuit memory. Never pretend
human legal menus are available; human actions are read in the logical history.
"""
import json
from ranged001_policy import Strategy,need
from ranged002_state import dump
from ranged004_pair import Pair
from ranged005_pair import memory,restore_pair,force
from ranged006_policy import BITS,event,candidate
MODES={'RANGED-H1':0,'RANGED-H1-C':1,'RANGED-H1-CS':3}
CONTEXT=('raid','ranged',1)  # fixed defender rule definition, not an opponent classifier
HOME=[163,164]  # pinned equal B13 formation, checked from R007 initial traces

def initial(mode):
    need(mode in MODES,'hybrid mode')
    p=Pair('base','ranged');p.sides[1].home=tuple(HOME)
    return p,{}

def restore_branch(mode,records):
    p,events=initial(mode)
    if not records:return p,events
    last=records[-1]['evidence']['hybrid']
    need(last['mode']==mode,'branch mode identity')
    p=restore_pair(p.names,last['memory_after'])
    need(p.sides[1].variant=='ranged' and p.sides[1].side==1 and list(p.sides[1].home)==HOME,'branch defender state')
    events=json.loads(json.dumps(last['events_after']))
    need(set(events)<=set(('cover','shot','raid')),'branch event schema')
    return p,events

def decide(mode,records,row,hist,z,t,facts,d,base):
    need(row['side']==1,'defender only')
    p,events=restore_branch(mode,records)
    pre=memory(p);before=json.loads(json.dumps(events))
    natural=p.choose(row,hist,z,t,facts,d,base);n=natural
    f=event(natural,1)
    if f is not None and f not in events:
        aid=candidate(f,CONTEXT,natural,row,facts,z,t)
        enabled=bool(MODES[mode]&BITS[f])
        status='disabled' if not enabled else 'unavailable' if aid is None else 'already_natural' if aid==natural['chosen'] else 'applied'
        if status=='applied':p,n=force(p,pre,natural,row,hist,z,t,facts,d,aid)
        events[f]=dict(status=status,step=len(hist)+1,natural=natural['chosen'],actual=n['chosen'],candidate=aid)
    need(n['chosen'] in row['legal_ids'],'hybrid chosen legality')
    return n,dict(mode=mode,memory_before=pre,memory_after=memory(p),events_before=before,events_after=events,
        natural=natural,actual=n,prior_ai_serial=records[-1]['serial'] if records else None)

def select(P,req,text,actions,model,records,mode):
    # Reuse exact original input checks and compare original greedy result.
    baseline,evidence=P.select(req,text,actions,model)
    graph=json.loads(P.normalize(json.dumps(req['graph'],allow_nan=False).encode()))
    row=dict(side=req['side'],round=req['round'],values=req['values'],
        legal_ids=graph['active_action_ids'],action_types=req['action_types'],
        slots={k:P.cells(text,k) for k in P.ROWS})
    facts=P.scene(graph,row,P.board_rows(text),P.NAMES,set(row['legal_ids']))
    hist=P.previous(actions,req['creature_values'],req['start_total'])
    x=P.matrix(graph,row);z=P.forecasts(x,model);t=P.tactics(graph,row)
    need(P.greedy(row,hist,z,t)==baseline,'original greedy parity')
    need(evidence['actor']==facts['actor'] and evidence['history']==len(hist),'native evidence parity')
    # The first AI request follows human action(s), unlike two-sided initial
    # observation. Check surviving defender archangel's initial footprint.
    if not records:
        angel=next((v for v in facts['stacks'] if v['id']=='1:6'),None)
        if angel is not None:need(sorted(angel['hexes'])==HOME,'B13 defender home changed')
    from castle_tactics007 import geometry,edges
    _,d=geometry(tuple(sorted((a,b) for a,b,_ in edges(graph,('Hex','Adjacent','Hex')))))
    n,hybrid=decide(mode,records,row,hist,z,t,facts,d,baseline)
    hybrid['legal']=[dict(id=a,**facts['actions'][str(a)],forecast_enemy=float(z[i][8]),forecast_own=float(z[i][9])) for i,a in enumerate(row['legal_ids'])]
    evidence.update(chosen=n['chosen'],action=n['action'],hybrid=hybrid,baseline=baseline)
    return n['chosen'],evidence
