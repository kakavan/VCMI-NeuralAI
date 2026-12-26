#!/usr/bin/env python3
import unittest
from human004_policy import allocate,footprints,Unified,plan_candidate
from human004_stats import CELLS,ROOTS,ROOT_SEEDS,BATTLE_SEEDS
class Tests(unittest.TestCase):
    def test_schedule(self):
        self.assertEqual(len(CELLS),15);self.assertEqual(len(CELLS)*len(BATTLE_SEEDS),180)
        self.assertEqual(len(ROOTS)*len(ROOT_SEEDS)*2,96)
    def test_disjoint(self):
        self.assertEqual(len(allocate([('a',[(1,2)]),('b',[(2,3)])])),1)
        self.assertEqual(allocate([('a',[(1,2)]),('b',[(2,3),(4,5)])]),[('a',(1,2)),('b',(4,5))])
        self.assertEqual(allocate([]),[])
    def test_footprints(self):
        d=[[abs(a%15-b%15)+abs(a//15-b//15) for b in range(165)] for a in range(165)]
        ally=dict(hexes=[14,15],Speed=2);target=dict(hexes=[30])
        out=footprints(ally,target,{14,15,30,31},d,0)
        self.assertTrue(all(p[0]//15==p[1]//15 and not set(p)&{30,31} for p in out))
    def test_protected(self):
        for actor in ('0:1','0:4','0:6'):
            f=dict(actor=actor,stack_columns=['Qty'],stacks=[dict(id=actor,stats=[1])])
            self.assertIsNone(plan_candidate(dict(side=0),f,[],[],None,{},False))
    def test_plan_requires_two_legal_estimates(self):
        # Synthetic regular-grid distance for unit test only. Real engine uses
        # normalized hex geometry. Target at cell 82, current actor next to it.
        cols=['Qty','HP left','HP','Speed','Dmg (min)','Dmg (max)','Queue','State']
        def stack(k,h,q,order,ret=True,unlimited=False):
            return dict(id=k,hexes=[h],stats=[q,10,10,5,2,3,order,'WAR'],
                can_retaliate=ret,unlimited_retaliation=unlimited)
        stacks=[stack('0:0',80,20,0),stack('0:2',65,20,2),stack('0:3',96,20,3),
                stack('1:5',82,10,1)]
        facts=dict(actor='0:0',stack_columns=cols,stacks=stacks,
            actions={'1':dict(type=3,actor='0:0',target='1:5',end_hexes=[81])})
        row=dict(side=0,round=3,legal_ids=[1]);z=[[0.]*10];t=[[0.]*19]
        d=[[abs(a%15-b%15)+abs(a//15-b//15) for b in range(165)] for a in range(165)]
        p=plan_candidate(row,facts,z,t,d,{},False)
        self.assertIsNotNone(p);self.assertEqual(p['target'],'1:5')
        self.assertEqual(len(p['assignment']),2)
        stacks[-1]['unlimited_retaliation']=True
        self.assertIsNone(plan_candidate(row,facts,z,t,d,{},False))
        stacks[-1]['unlimited_retaliation']=False
        stacks[-1]['can_retaliate']=False
        self.assertIsNone(plan_candidate(row,facts,z,t,d,{},False))
        stacks[-1]['can_retaliate']=True
        stacks[0]['stats'][0]=1
        self.assertIsNone(plan_candidate(row,facts,z,t,d,{},False))
    def test_initial_memory(self):
        u=Unified(('h2','ranged'),(True,False));self.assertEqual(u.p.names,('ranged','ranged'));self.assertEqual(u.plans,{'0':None,'1':None})
if __name__=='__main__':unittest.main()
