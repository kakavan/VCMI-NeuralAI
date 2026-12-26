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
    def test_initial_memory(self):
        u=Unified(('h2','ranged'),(True,False));self.assertEqual(u.p.names,('ranged','ranged'));self.assertEqual(u.plans,{'0':None,'1':None})
if __name__=='__main__':unittest.main()
