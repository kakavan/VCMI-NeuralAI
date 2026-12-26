#!/usr/bin/env python3
"""Predeclared RANGED006 first-round factor rules; observation only."""
from ranged001_policy import need,slot,stack_map,alive_shooters
FACTORS=('cover','shot','raid')
BITS=dict(zip(FACTORS,(1,2,4)))
CONTEXTS=(('team','ranged',0),('ranged','team',0),('raid','ranged',1))
SEEDS=tuple(range(994101,994117))

def event(note,focal):
    if note['side']!=focal or note['round']!=1:return None
    a=note['action'];k=a['type'];i=slot(note['actor'])
    if i==2 and k in (0,1,2):return 'cover'
    if i in (1,4) and k==4:return 'shot'
    if i==6 and k==3 and note['reason'] in ('raid_shooter','tempo_shooter_raid'):return 'raid'
    return None

def candidate(factor,context,note,row,facts,z,t):
    """No step/seed/action ID from older battles is an input."""
    att,dfn,s=context;need(context in CONTEXTS and row['side']==s,'factor context')
    ids=row['legal_ids'];actions=facts['actions'];i={a:k for k,a in enumerate(ids)}
    need(set(actions)==set(map(str,ids)) and len(ids)==len(z)==len(t),'legal factor menu')
    b=note['chosen'];old=actions[str(b)]
    def rank(a):return (-float(z[i[a]][8]),float(z[i[a]][9]),a)
    def kind(a):return actions[str(a)]['type']
    def target(a):return actions[str(a)]['target']
    def pick(pool,key=rank):
        return min(pool,key=key) if pool else None
    if factor=='cover':
        # Support vs stationary control. RANGED005 cover and wait rules.
        if old['type']==2:
            return pick([a for a in ids if kind(a) in (0,1)])
        return pick([a for a in ids if kind(a)==2 and float(t[i[a]][8])>0],
                    lambda a:(-float(t[i[a]][8]),*rank(a)))
    if factor=='shot' and context==('team','ranged',0):
        # Candidate suggested by both prior TEAM attack source replays.
        # If already targeting that stack the rule is a genuine no-op.
        target_id=f'{1-s}:6'
        if old['target']==target_id:return b
        return pick([a for a in ids if kind(a)==4 and target(a)==target_id])
    need(factor in ('shot','raid'),'factor identity')
    shooters={v['id'] for v in alive_shooters(stack_map(facts),1-s,True)}
    k=4 if factor=='shot' else 3
    return pick([a for a in ids if kind(a)==k and target(a) in shooters and target(a)!=old['target']])
