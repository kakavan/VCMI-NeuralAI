#!/usr/bin/env python3
import unittest
from ranged003_study import alternatives,same_target_ids,legal_rows,opportunity
class Tests(unittest.TestCase):
    def test_reply_choices(self):
        rows=[dict(id=i,type=k,target=t,forecast_enemy=e,forecast_own=o) for i,k,t,e,o in
              [(1,3,'0:6',.9,.4),(2,3,'0:6',.8,.4),(3,4,'0:1',.7,.2),(4,2,None,.95,.1)]]
        self.assertEqual(alternatives(rows,1),[dict(action=2,role='best_forecast_attack'),dict(action=3,role='different_target')])
        self.assertEqual(alternatives(rows[:1],1),[])
        self.assertEqual(alternatives(rows[3:],4),[])
    def test_same_target(self):
        q=dict(action_types={'1':3,'2':3,'3':3,'4':2},graph=dict(active_action_ids=[1,2,3,4],edges={
            "('Unit', 'IsMeleedBy', 'Action')":dict(index=[[0,0,1],[1,2,3]],attrs=[[0.,1.]]*3),
            "('Action', 'EndsAt', 'Hex')":dict(index=[[1,2,3,4],[12,13,14,15]])}))
        self.assertEqual(same_target_ids(q,1),[(1,[12]),(2,[13])])
        with self.assertRaises(ValueError):same_target_ids(q,4)
    def test_menu(self):
        row=dict(legal_ids=[2,3]);facts=dict(actions={'2':dict(type=3,actor='1:6',target='0:1',end_hexes=[5]),'3':dict(type=1,actor='1:6',target=None,end_hexes=[])})
        rows=legal_rows(row,facts,[[0]*8+[.8,.4],[0]*8+[.1,.2]])
        n=dict(actor='1:6',side=1,round=1,chosen=2,stacks=[dict(id='1:6',speed=18,queue=0,state='A')])
        o=opportunity(rows,n,'0:1')
        self.assertEqual(o['root_target_attack_count'],1);self.assertEqual(o['shooter_targets'],['0:1'])
        self.assertEqual(o['best_attack_forecast'],.8)
if __name__=='__main__':unittest.main()
