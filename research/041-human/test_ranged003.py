#!/usr/bin/env python3
import unittest
from ranged003_study import alternatives,same_target_ids,legal_rows,opportunity
from ranged001_tempo import make_strategy
from ranged002_state import dump,restore,override,category
from test_ranged001 import setup
class Tests(unittest.TestCase):
    def opponent_fixture(self,own):
        row,h,z,t,f,d,base=setup(actor=f'{1-own}:6',round=2)
        row['side']=1-own
        f['actions']['14']['target']=f'{own}:1'
        f['actions']['15']['target']=f'{own}:1'
        # Same target, different legal footprint, mirroring the failed 1098->1097 case.
        f['actions']['16']=dict(type=3,actor=f'{1-own}:6',target=f'{own}:1',end_hexes=[12])
        row['legal_ids'].append(16);row['action_types']['16']=3
        z.append([0.]*10);t.append([0.]*19)
        return row,h,z,t,f,d,base
    def test_uncategorized_enemy_reply_all_types(self):
        for variant in ('raid','team','tempo'):
            for own in (0,1):
                p=make_strategy(variant,own);p.choose(*setup())
                row,h,z,t,f,d,base=self.opponent_fixture(own)
                pre=dump(p);natural=p.choose(row,h,z,t,f,d,base)
                self.assertIsNone(category(natural))
                self.assertEqual(natural['reason'],'base_opponent')
                for aid in (10,11,12,13,15,16):
                    with self.subTest(variant=variant,side=own,aid=aid):
                        obj,note=override(pre,natural,row,f,z,t,d,aid,h)
                        self.assertEqual(note['reason'],'forced_enemy_response')
                        self.assertEqual(note['chosen'],aid)
                        self.assertEqual(note['action'],f['actions'][str(aid)])
                        self.assertEqual(note['natural_action'],base)
                        self.assertEqual(note['baseline'],base)
                        self.assertEqual(note['override'],True)
                        i=row['legal_ids'].index(aid)
                        expected=restore(pre)
                        expected.choose(dict(row,legal_ids=[aid],action_types={str(aid):f['actions'][str(aid)]['type']}),
                                        h,z[i:i+1],t[i:i+1],dict(f,actions={str(aid):f['actions'][str(aid)]}),d,aid)
                        self.assertEqual(dump(obj),dump(expected))
                with self.assertRaises(ValueError):override(pre,natural,row,f,z,t,d,999999,h)
    def test_forced_enemy_pursuit_records_actual_not_rejected_action(self):
        p=make_strategy('team',0);p.choose(*setup())
        row,h,z,t,f,d,base=self.opponent_fixture(0)
        p.withdraw_intent['0:6']=[15]
        f['actions']['16']['target']='0:6'
        pre=dump(p);natural=p.choose(row,h,z,t,f,d,14)
        self.assertNotIn('1:6',p.pursuers)
        obj,note=override(pre,natural,row,f,z,t,d,16,h)
        self.assertEqual(obj.pursuers['1:6'],dict(target='0:6',round=2))
        self.assertEqual(obj.withdrawn['0:6'],2)
        # Reverse: rejected natural pursuit must not be recorded for a forced DEFEND.
        natural_obj=restore(pre)
        natural=natural_obj.choose(row,h,z,t,f,d,16)
        self.assertIn('1:6',natural_obj.pursuers)
        obj,note=override(pre,natural,row,f,z,t,d,11,h)
        self.assertNotIn('1:6',obj.pursuers)
        self.assertEqual(obj.withdrawn['0:6'],2)
    def test_unknown_own_reason_fails_closed(self):
        p=make_strategy('team',0);row,h,z,t,f,d,base=setup()
        pre=dump(p);note=p.choose(row,h,z,t,f,d,base)
        note=dict(note,reason='unclassified_own_action')
        with self.assertRaises(ValueError):override(pre,note,row,f,z,t,d,11,h)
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
