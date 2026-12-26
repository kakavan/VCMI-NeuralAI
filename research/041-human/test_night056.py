#!/usr/bin/env python3
import unittest
from night056_policy import Unified,allocate,footprints
from night056_stats import *
class Tests(unittest.TestCase):
    def test_schedule(self):
        self.assertEqual(len(A_CELLS),39)
        self.assertEqual(len(A_CELLS)*len(A_SEEDS),2496)
        self.assertEqual(len(b_cells('g'))*len(B_SEEDS),3952)
        self.assertEqual(len(b_cells('sf'))*len(B_SEEDS),3120)
        self.assertFalse(set(A_SEEDS)&set(B_SEEDS))
    def test_aliases(self):
        for name in VARIANTS:
            u=Unified((name,'team'),(True,False))
            self.assertEqual(u.p.names,('ranged','team'))
            self.assertEqual(u.modes[0],name)
    def test_selection(self):
        v={k:dict(eligible=True,improved=2,mean_own_delta=-1.) for k in VARIANTS}
        self.assertEqual(select(v),'g')
        v['g']['eligible']=False;self.assertEqual(select(v),'sf')
        for x in v.values():x['eligible']=False
        self.assertIsNone(select(v))
    def test_spatial(self):
        self.assertEqual(len(allocate([('a',[(1,2)]),('b',[(2,3)])])),1)
        self.assertEqual(len(allocate([('a',[(1,2)]),('b',[(3,4)])])),2)
if __name__=='__main__':unittest.main()
