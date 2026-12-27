#!/usr/bin/env python3
import unittest
from sfguard002_policy import Unified,protect_intercept
from sfguard002 import CELLS,OLD_CELLS,SEEDS,development_checks
class Tests(unittest.TestCase):
    def setUp(self):
        self.d=[[abs(i-j) for j in range(165)] for i in range(165)]
        self.stacks={'1:2':dict(id='1:2',Speed=9,hexes=[6,7]),'1:3':dict(id='1:3',Speed=6,hexes=[8]),
                     '0:1':dict(id='0:1',Shots=5,hexes=[0])}
        self.n=dict(type=3,target='1:2',end_hexes=[9,10])
        self.p=dict(type=3,target='1:3',end_hexes=[9,10])
    def test_veto(self):
        self.assertIsNotNone(protect_intercept(self.stacks,0,self.n,self.p,self.d))
    def test_no_veto(self):
        self.assertIsNone(protect_intercept(self.stacks,0,self.n,dict(self.p,end_hexes=[8,9]),self.d))
        self.assertIsNone(protect_intercept(self.stacks,0,self.n,self.n,self.d))
        self.stacks['0:1']['Shots']=0
        self.assertIsNone(protect_intercept(self.stacks,0,self.n,self.p,self.d))
        self.stacks['0:1']['Shots']=5;self.stacks['1:2']['hexes']=[30,31]
        self.assertIsNone(protect_intercept(self.stacks,0,self.n,self.p,self.d))
        self.stacks['1:2']['hexes']=[6,7];self.stacks['1:2']['Speed']=6
        self.assertIsNone(protect_intercept(self.stacks,0,self.n,self.p,self.d))
    def test_h1_shooter_noninferiority_gate(self):
        comparisons=[dict(side=0,opponent='team',vetoes=1,point_nonregression=True,
            effects=dict(own_shooter_remaining=dict(mean=4.,lower95=1.)))]
        h=dict(mean=-3.,lower95=-5.01)
        by_h1=dict(safe=dict(contexts=[dict(side=0,opponent='team',
            effects=dict(own_shooter_remaining=h))]))
        checks,anchor=development_checks(comparisons,by_h1)
        self.assertTrue(checks['shooter_gain_vs_sf'])
        self.assertFalse(checks['shooter_noninferiority_vs_h1'])
        self.assertFalse(all(checks.values()))
        self.assertEqual(anchor['lower95_pp'],-5.01)
        h['lower95']=-5.
        checks,_=development_checks(comparisons,by_h1)
        self.assertTrue(all(checks.values()))
        comparisons[0]['point_nonregression']=False
        checks,_=development_checks(comparisons,by_h1)
        self.assertFalse(all(checks.values()))
    def test_schedule(self):
        self.assertEqual(len(CELLS)*len(SEEDS),736);self.assertEqual(len(OLD_CELLS),15)
        u=Unified(('safe','team'),(True,False));self.assertEqual(u.p.names,('ranged','team'));self.assertEqual(u.modes[0],'safe')
if __name__=='__main__':unittest.main()
