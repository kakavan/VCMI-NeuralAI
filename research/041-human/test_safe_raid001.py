#!/usr/bin/env python3
import unittest
from safe_raid001_worker import eligible
from safe_raid001 import CELLS,SEEDS
class Tests(unittest.TestCase):
    def test_schedule(self):
        self.assertEqual(len(set(CELLS)),8);self.assertEqual(len(set(SEEDS)),32)
    def test_eligibility(self):
        for s in (0,1):
            row=dict(side=s,round=1);facts=dict(actor=f'{s}:6')
            n=dict(action=dict(type=3,target=f'{1-s}:4'),reason='raid_shooter',plan_event=None,plan_override=False,
                plan_before={'0':None,'1':None},plan_after={'0':None,'1':None},
                stacks=[dict(id=f'{1-s}:1',shots=22),dict(id=f'{1-s}:4',shots=23)],
                memory_before={str(s):dict(waited=1,home=[1,2],pending=False)})
            self.assertTrue(eligible(row,facts,n));self.assertFalse(eligible(dict(row,round=2),facts,n))
            self.assertFalse(eligible(row,facts,dict(n,plan_override=True)))
            n['memory_before'][str(s)]['waited']=None
            self.assertFalse(eligible(row,facts,n))
if __name__=='__main__':unittest.main()
