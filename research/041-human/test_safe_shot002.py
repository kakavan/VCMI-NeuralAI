#!/usr/bin/env python3
import unittest
from safe_shot002_worker import shot_choice,shooter_pressure
class Tests(unittest.TestCase):
    def test_observed_pressure(self):
        a=dict(actor='0:1',type=4,target='1:4')
        self.assertTrue(shooter_pressure(a))
        self.assertTrue(shooter_pressure(dict(a,target='1:1')))
        self.assertFalse(shooter_pressure(dict(a,target='1:6')))
        self.assertFalse(shooter_pressure(dict(a,actor='0:4')))
        self.assertFalse(shooter_pressure(dict(a,type=3)))
        self.assertFalse(shooter_pressure(None))
    def test_choice(self):
        a=dict(actor='1:1',end_hexes=[44],target='0:4',type=4)
        n=dict(action=a,plan_event=None,plan_override=False,stacks=[dict(id='0:1',shots=22),dict(id='0:4',shots=23)])
        row=dict(side=1,round=1,legal_ids=[1019,1016])
        facts=dict(actor='1:1',actions={'1019':a,'1016':dict(a,target='0:1')})
        self.assertEqual(shot_choice(row,facts,n),1016)
        self.assertIsNone(shot_choice(dict(row,round=2),facts,n))
        self.assertIsNone(shot_choice(dict(row,side=0),facts,n))
        self.assertIsNone(shot_choice(dict(row,legal_ids=[1019]),facts,n))
        self.assertIsNone(shot_choice(row,dict(facts,actor='1:4'),n))
        n['stacks'][0]['shots']=0
        self.assertIsNone(shot_choice(row,facts,n))
if __name__=='__main__':unittest.main()
