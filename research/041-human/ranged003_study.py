#!/usr/bin/env python3
"""RANGED003: observed legal action menus and a finite adversarial reply sample."""
from import_human041 import need,encoded,digest
from ranged001_policy import slot,side

def legal_rows(row,facts,z):
    ids=row['legal_ids'];actions=facts['actions']
    need(len(ids)==len(z) and set(map(str,ids))==set(actions),'observed legal coverage')
    return [dict(id=a,**actions[str(a)],forecast_enemy=float(z[i][8]),forecast_own=float(z[i][9]))
            for i,a in enumerate(ids)]
def alternatives(rows,base):
    need(base in {r['id'] for r in rows},'reply baseline')
    def key(r):return (-r['forecast_enemy'],r['forecast_own'],r['id'])
    pool=[r for r in rows if r['id']!=base];chosen=[]
    attacks=[r for r in pool if r['type'] in (3,4)]
    if attacks:
        a=min(attacks,key=key);chosen.append(dict(action=a['id'],role='best_forecast_attack'))
    # A different target is a genuinely distinct tactical reply; prefer a
    # shooter when possible. Otherwise sample another legal attack or move.
    used={r['action'] for r in chosen};first=next((r for r in rows if r['id'] in used),None)
    base_row=next(r for r in rows if r['id']==base)
    exclude={base_row['target']}
    if first:exclude.add(first['target'])
    different=[r for r in attacks if r['id'] not in used and r['target'] not in exclude]
    shooters=[r for r in different if slot(r['target']) in (1,4)]
    if shooters or different:
        a=min(shooters or different,key=key);chosen.append(dict(action=a['id'],role='different_target'))
    else:
        rem=[r for r in pool if r['id'] not in used]
        if rem:
            a=min(rem,key=key);chosen.append(dict(action=a['id'],role='other_legal_reply'))
    return chosen

def opportunity(rows,note,target):
    attacks=[r for r in rows if r['type'] in (3,4)]
    melee=[r for r in attacks if r['type']==3]
    target_ids=sorted({r['target'] for r in attacks})
    actor=next(v for v in note['stacks'] if v['id']==note['actor'])
    return dict(actor=note['actor'],side=note['side'],round=note['round'],speed=actor['speed'],queue=actor['queue'],
        state=actor['state'],legal_count=len(rows),attack_count=len(attacks),melee_count=len(melee),
        attack_targets=target_ids,shooter_targets=[x for x in target_ids if slot(x) in (1,4)],
        root_target_attack_count=sum(r['target']==target for r in attacks),
        root_target_footprints=sorted({tuple(r['end_hexes']) for r in melee if r['target']==target}),
        best_attack_forecast=max((r['forecast_enemy'] for r in attacks),default=None),
        best_legal_forecast=max(r['forecast_enemy'] for r in rows),
        natural_choice=note['chosen'],legal_sha256=digest(encoded(rows)))
def same_target_ids(q,base):
    g=q['graph'];types=q['action_types'];ids=g['active_action_ids']
    need(base in ids and types[str(base)]==3,'melee root')
    e=g['edges']["('Unit', 'IsMeleedBy', 'Action')"]
    target={}
    for u,a,v in zip(*e['index'],e['attrs']):
        if a in ids and list(v)==[0.,1.]:
            need(a not in target,'unique melee target');target[a]=u
    need(base in target,'root melee target')
    ends={}
    e=g['edges']["('Action', 'EndsAt', 'Hex')"]
    for a,h in zip(*e['index']):ends.setdefault(a,[]).append(h)
    menu=sorted(a for a in ids if types[str(a)]==3 and target.get(a)==target[base])
    need(all(ends.get(a) for a in menu),'attack footprint')
    return [(a,sorted(ends[a])) for a in menu]
