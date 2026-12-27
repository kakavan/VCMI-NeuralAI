#!/usr/bin/env python3
import unittest
from test_ranged001 import setup
from ranged004_pair import Pair
from ranged005_pair import memory
from sfguard002_policy import Unified
from midbranch001_core import alternatives,forced_choose

class Tests(unittest.TestCase):
    def test_menu_shot(self):
        ids=[1,2,3,4,5]
        acts={'1':dict(type=4,target='1:1'),'2':dict(type=0,target=None),'3':dict(type=4,target='1:2'),
              '4':dict(type=4,target='1:2'),'5':dict(type=1,target=None)}
        z=[[0.]*10 for _ in ids];z[3][8]=5.
        out=alternatives(1,ids,acts,z,3)
        self.assertEqual([(o['action'],o['role']) for o in out],[(2,'wait'),(5,'defend'),(4,'shoot_1:2')])
    def test_menu_move_and_melee(self):
        ids=[1,2,3,4]
        acts={str(i):dict(type=k,target=None) for i,k in zip(ids,(2,2,2,3))}
        z=[[0.]*10 for _ in ids];z[1][8]=3.;z[1][9]=2.;z[2][9]=1.
        self.assertEqual([o['action'] for o in alternatives(1,ids,acts,z,3)],[2,3])
        self.assertEqual(alternatives(4,ids,acts,z,3),[])
    def test_forced_equals_natural_keeps_memory(self):
        a=Unified(('ranged','safe'),(False,True));b=Pair('ranged','ranged')
        row,h,z,t,f,d,base=setup()
        natural=b.choose(*setup())
        note=forced_choose(a,row,h,z,t,f,d,base,natural['chosen'])
        self.assertEqual(note['chosen'],natural['chosen'])
        self.assertEqual(memory(a.p),memory(b))
    def test_forced_other_action(self):
        a=Unified(('ranged','safe'),(False,True))
        row,h,z,t,f,d,base=setup()
        natural=Pair('ranged','ranged').choose(*setup())['chosen']
        other=next(x for x in row['legal_ids'] if x!=natural)
        note=forced_choose(a,row,h,z,t,f,d,base,other)
        self.assertEqual((note['chosen'],note['natural_action'],note['forced']),(other,natural,True))
        self.assertEqual(note['memory'],memory(a.p))
        self.assertIsNone(note['plan_after']['0'])
    def test_illegal(self):
        a=Unified(('ranged','safe'),(False,True))
        row,h,z,t,f,d,base=setup()
        with self.assertRaises(ValueError):forced_choose(a,row,h,z,t,f,d,base,999)
if __name__=='__main__':unittest.main()
