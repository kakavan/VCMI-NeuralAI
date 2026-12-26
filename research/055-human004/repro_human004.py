#!/usr/bin/env python3
"""Synthetic checks of HUMAN004 planner behaviour (no engine). Run from research/041-human or pass its path."""
import sys
sys.path.insert(0,sys.argv[1] if len(sys.argv)>1 else '.')
from human004_policy import plan_candidate,depth
cols=['Qty','HP left','HP','Speed','Dmg (min)','Dmg (max)','Queue','State']
def stack(k,h,q,order):
    return dict(id=k,hexes=[h],stats=[q,10,10,5,2,3,order,'WAR'],can_retaliate=True,unlimited_retaliation=False)
d=[[abs(a%15-b%15)+abs(a//15-b//15) for b in range(165)] for a in range(165)]
z=[[0.]*10];t=[[0.]*19]
def facts(stacks,target_hex_end):
    return dict(actor='0:0',stack_columns=cols,stacks=stacks,actions={'1':dict(type=3,actor='0:0',target='1:5',end_hexes=[target_hex_end])})
# 1) guarded mode: footprint estimate is not limited to the depth<=5 rule that followups must obey
s=[stack('0:0',79,20,0),stack('0:2',62,20,2),stack('0:3',111,20,3),stack('1:5',80,10,1),stack('1:0',65,1,4)]
p=plan_candidate(dict(side=0,round=3,legal_ids=[1]),facts(s,79),z,t,d,{},True)
print('plan:',p is not None,'assigned:',[(a['actor'],a['hexes'],depth(a['hexes'],0)) for a in p['assignment']])
print('assigned footprints violating followup depth<=5:',sum(depth(a['hexes'],0)>5 for a in p['assignment']))
# 2) weak-actor gate: a nearly dead stack can never open a plan (owner's bait principle is excluded)
s[0]=stack('0:0',79,1,0)
print('weak opener gets a plan:',plan_candidate(dict(side=0,round=3,legal_ids=[1]),facts(s,79),z,t,d,{},True) is not None)
