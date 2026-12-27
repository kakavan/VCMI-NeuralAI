#!/usr/bin/env python3
"""Additional SAFE veto; static projections only, unsupported cases abstain."""
from copy import deepcopy
from fizmig058_sequence import predict as sequence, facts as stack_facts, ceilq, ORDINARY
from fizmig059_queue import contract
from fizmig060_reach import predict as reach
from fizmig057_damage import bounds

def assess_guard(row,facts,natural,proposed,d):
    def no(reason,**kw):return dict(veto=False,reason=reason,**kw)
    if natural['type']!=3 or proposed['type']!=3 or natural['target']==proposed['target']:
        return no('not_distinct_melee')
    if not natural['end_hexes'] or sorted(natural['end_hexes'])!=sorted(proposed['end_hexes']):
        return no('different_footprint')
    c=dict(actor=facts['actor'],round=row['round'],action=natural,stack_columns=facts['stack_columns'],stacks=facts['stacks'])
    s=stack_facts(c);actor=s[c['actor']];x=s[natural['target']];y=s[proposed['target']]
    if actor['creature'] not in ORDINARY or x['creature'] not in ORDINARY:return no('unsupported_natural_damage')
    if not contract(c):return no('queue_contract')
    shooters=[v for v in s.values() if v['id'][0]==actor['id'][0] and v['id'].split(':')[1] in ('1','4') and (v['Shots'] or 0)>0]
    if 'A' not in x['State']:return no('natural_target_already_acted')
    pending=[v for v in shooters if 'A' in v['State'] and type(v['Queue']) is int and x['Queue']<v['Queue']]
    if not pending:return no('no_pending_shooter_after_target')
    # Same hypothetical landing for both choices; keep every other living
    # footprint fixed. Current order is observed, not a post-attack forecast.
    projected=deepcopy(c)
    for v in projected['stacks']:
        if v['id']==actor['id']:v['hexes']=list(natural['end_hexes'])
    edges=[[i,j] for i in range(165) for j in range(165) if int(d[i][j])==1]
    projected['actor']=x['id'];xt={k for k,_ in reach(projected,edges)['melee']}
    projected['actor']=y['id'];yt={k for k,_ in reach(projected,edges)['melee']}
    if yt.intersection(v['id'] for v in shooters):return no('planned_target_also_static_threat')
    vulnerable=[v for v in pending if v['id'] in xt]
    if not vulnerable:return no('natural_target_no_static_path')
    p=sequence(c)
    if p['scope']!='ordinary_sequence' or not p['branches']:return no('unsupported_sequence')
    remain=max(b['target_hp'][1] for b in p['branches'])
    actor_min=min(b['actor_hp'][0] for b in p['branches'])
    max_qty=ceilq(remain,x['HP'])
    if actor_min<=0 or max_qty>=x['Qty']:
        return no('no_guaranteed_surviving_intercept_and_reduction',actor_min_hp=actor_min,target_max_hp=remain)
    threats=[]
    for v in vulnerable:
        old=bounds(x,v)['effective']
        if remain:
            reduced=dict(x,Qty=max_qty,**{'HP left':remain-(max_qty-1)*x['HP']})
            new=bounds(reduced,v)['effective']
        else:new=[0,0]
        if new[1]<old[1]:threats.append(dict(id=v['id'],queue=v['Queue'],old_upper_hp=old[1],reduced_upper_hp=new[1]))
    if not threats:return no('no_reduction_in_clipped_damage_upper_bound')
    return dict(veto=True,reason='static_threat_upper_bound_reduction',natural_target=x['id'],planned_target=y['id'],
        endpoint=natural['end_hexes'],natural_target_queue=x['Queue'],natural_target_qty=x['Qty'],
        max_remaining_qty=max_qty,actor_min_hp=actor_min,target_max_hp=remain,threats=threats,
        sequence_branches=p['branches'],reach='static_projected_no_other_moves',
        queue_scope='observed_before_action_not_post_attack')
