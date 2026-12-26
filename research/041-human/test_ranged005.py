#!/usr/bin/env python3
import unittest
from test_ranged001 import setup
from ranged004_pair import Pair
from ranged005_pair import memory,restore_pair,force,menu,select
class Tests(unittest.TestCase):
    def test_roundtrip(self):
        for names in (('ranged','team'),('team','ranged'),('raid','ranged')):
            p=Pair(*names);p.choose(*setup());pre=memory(p)
            a=p.choose(*setup());b=restore_pair(names,pre).choose(*setup())
            self.assertEqual(a,b)
    def test_force_raid(self):
        p=Pair('team','ranged');p.choose(*setup())
        row,h,z,t,f,d,base=setup()
        f['actions']['16']=dict(type=3,actor='0:6',target='1:1',end_hexes=[12])
        row['legal_ids'].append(16);row['action_types']['16']=3;z.append([0.]*10);t.append([0.]*19)
        pre=memory(p);n=p.choose(row,h,z,t,f,d,base)
        opts=menu(dict(label='attacker_raid'),n,row,f,z,t)
        aid=16 if n['chosen']==14 else 14
        self.assertIn(n['chosen'],(14,16))
        self.assertEqual(opts,[dict(action=aid,role='same_target_other_footprint')])
        new,n=force(p,pre,n,row,h,z,t,f,d,aid)
        self.assertEqual(n['chosen'],aid)
        self.assertIn('0:6',new.sides[0].pending)
        self.assertEqual(memory(new)['1'],memory(p)['1'])
    def test_force_observer_pursuit(self):
        p=Pair('raid','team');p.choose(*setup())
        row,h,z,t,f,d,base=setup(actor='0:5')
        p.sides[1].withdraw_intent['1:6']=[29]
        f['actions']['14']['type']=2;f['actions']['14']['target']=None
        row['action_types']['14']=2
        pre=memory(p);n=p.choose(row,h,z,t,f,d,14)
        # Ordinary support intervention: movement -> defend.
        q,n=force(p,pre,n,row,h,z,t,f,d,11)
        self.assertEqual(n['chosen'],11)
        self.assertEqual(q.sides[1].withdrawn['1:6'],1)
        self.assertNotIn('0:5',q.sides[1].pursuers)
    def test_select_first(self):
        def n(step,actor,reason,k):
            return dict(step=step,round=1,side=int(actor[0]),actor=actor,reason=reason,chosen=step,action=dict(type=k,target='1:1'))
        notes=[n(1,'0:6','raid_wait',0),n(3,'0:2','guard_cover',2),n(4,'0:1','shoot_enemy_shooter',4),n(5,'0:6','raid_shooter',3),n(6,'1:6','raid_shooter',3),n(7,'0:6','base_raid_only',2)]
        self.assertEqual([x['step'] for x in select(notes)],[3,4,5,6])
if __name__=='__main__':unittest.main()
