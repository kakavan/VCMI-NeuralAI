#!/usr/bin/env python3
import unittest
from human003_policy import candidates,followup
class Tests(unittest.TestCase):
    def row(self,a,k,target=None,end=()):
        return dict(id=a,type=k,actor='0:2',target=target,end_hexes=list(end),forecast_enemy=.9,forecast_own=.6,tactical=[0.]*19)
    def test_bait_footprints(self):
        rows=[self.row(1,3,'1:6',[10,11]),self.row(2,3,'1:6',[11,12]),self.row(3,3,'1:6',[12,13]),self.row(4,0),self.row(5,1),self.row(6,3,'1:5',[4,5])]
        out=candidates('H076',dict(recorded=1,greedy005=2),rows)
        self.assertEqual({r['action'] for r in out},{1,2,3,4,5})
        self.assertEqual(out[1]['roles'],['greedy','same_target_footprint'])
    def test_followup(self):
        j=dict(continuation='coordinated',root_round=6,step=76,root_actor='0:2',focus_target='1:6')
        row=dict(side=0,round=6,legal_ids=[1,2]);v=dict(id='1:6',can_retaliate=False,unlimited_retaliation=False)
        f=dict(actor='0:5',stacks=[v],actions={'1':dict(type=1,target=None),'2':dict(type=3,target='1:6')});z=[[0.]*10]*2
        self.assertEqual(followup(j,row,f,z,1,78),2)
        v['can_retaliate']=True;self.assertEqual(followup(j,row,f,z,1,78),1)
        v['can_retaliate']=False;v['unlimited_retaliation']=True;self.assertEqual(followup(j,row,f,z,1,78),1)
        v['unlimited_retaliation']=False;row['round']=7;self.assertEqual(followup(j,row,f,z,1,78),1)
        row['round']=6;self.assertEqual(followup(j,row,f,z,1,85),1)
if __name__=='__main__':unittest.main()
