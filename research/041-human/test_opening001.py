#!/usr/bin/env python3
import unittest
import opening001 as O
class Tests(unittest.TestCase):
    def test_menu(self):
        names=('near_ally_value','shooter_cover_gain','melee_threat_value','shoot_threat_value')
        root=dict(legal_ids=[10,20,30,40,50],forecast=[[0.]*10]*5,
            features={str(i):dict(type=k,features=dict.fromkeys(names,0.)) for i,k in zip([10,20,30,40,50],[3,3,0,2,2])})
        self.assertEqual(O.menu(dict(baseline=10,variant=20),root),[10,20,30,40])
        root['legal_ids']=[10,20]
        self.assertEqual(O.menu(dict(baseline=10,variant=20),root),[10,20])
    def test_seed_split(self):
        self.assertEqual(len(set(O.SEEDS)),8)
        self.assertFalse(set(O.SEEDS[:4])&set(O.SEEDS[4:]))
if __name__=='__main__':unittest.main()
