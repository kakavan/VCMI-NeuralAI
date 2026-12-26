#!/usr/bin/env python3
"""HUMAN003 fixed candidate menus and bounded observed retaliation followup."""
from ranged001_policy import need
SEEDS=tuple(range(996101,996109))
COMBO={'H054','H076','H078'}
def candidates(root,cap,rows):
    ids={r['id']:r for r in rows}
    need(len(ids)==len(rows) and cap['recorded'] in ids and cap['greedy005'] in ids,'legal menu')
    human=ids[cap['recorded']];out={}
    def add(a,role):
        if a is not None:out.setdefault(a['id'],dict(action=a['id'],roles=[],semantics={k:a[k] for k in ('type','actor','target','end_hexes')}))['roles'].append(role)
    def rank(r):return (-r['forecast_enemy'],r['forecast_own'],r['id'])
    def best(pool,key=rank):return min(pool,key=key) if pool else None
    add(human,'human');add(ids[cap['greedy005']],'greedy')
    for k,name in ((0,'wait'),(1,'defend')):add(best([r for r in rows if r['type']==k]),name)
    if root=='H076':
        for r in sorted(rows,key=lambda x:x['id']):
            if r['type']==3 and r['target']==human['target']:add(r,'same_target_footprint')
    elif root=='H054':
        add(best([r for r in rows if r['type']==3 and r['target']==human['target'] and r['id'] not in out],
                 lambda r:(r['tactical'][5]+r['tactical'][6],*rank(r))),'same_target_safer_proxy')
    elif root=='H078':
        for r in sorted(rows,key=lambda x:x['id']):add(r,'all_legal')
    else:
        add(best([r for r in rows if r['type']==2 and r['id'] not in out],
                 lambda r:(-r['tactical'][8],r['tactical'][5]+r['tactical'][6],*rank(r))),'cover_proxy')
    need(2<=len(out)<=6,'bounded choices')
    return list(out.values())
def followup(j,row,facts,z,base,step):
    """One same-round priority, not an unrestricted planner.
    No hidden information; actual retaliation and legal action edges only.
    Target is a predeclared research intent, not inferred from outcome."""
    if j['continuation']!='coordinated' or row['side']!=0 or row['round']!=j['root_round'] or not j['step']<step<=j['step']+8:return base
    if facts['actor']==j['root_actor']:return base
    target=next((v for v in facts['stacks'] if v['id']==j['focus_target']),None)
    if target is None or target['can_retaliate'] or target['unlimited_retaliation']:return base
    ids=row['legal_ids'];actions=facts['actions'];i={a:n for n,a in enumerate(ids)}
    legal=[a for a in ids if actions[str(a)]['type']==3 and actions[str(a)]['target']==j['focus_target']]
    if not legal:return base
    if base in legal:return base
    return min(legal,key=lambda a:(-float(z[i[a]][8]),float(z[i[a]][9]),a))
