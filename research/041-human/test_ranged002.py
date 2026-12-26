#!/usr/bin/env python3
import unittest
from test_ranged001 import setup
from ranged001_tempo import make_strategy
from ranged002_state import dump,restore,menu,override,category
class Tests(unittest.TestCase):
    def test_role_category(self):
        n=dict(reason='tempo_shooter_raid',actor='0:2',tempo=dict(roles=['0:2']))
        self.assertEqual(category(n),'raid')
        n['tempo']['roles']=['0:6','0:2']
        self.assertEqual(category(n),'secondary')
    def test_roundtrip(self):
        for v in ('raid','team','tempo'):
            p=make_strategy(v,0);p.choose(*setup());d=dump(p)
            a=p.choose(*setup());b=restore(d).choose(*setup())
            self.assertEqual(a,b);self.assertEqual(dump(p),dump(restore(dump(p))))
    def test_forced_raid_and_hold(self):
        p=make_strategy('team',0)
        row,h,z,t,f,d,base=setup()
        pre=dump(p);natural=p.choose(row,h,z,t,f,d,base)
        self.assertEqual(category(natural),'wait')
        self.assertEqual(menu(natural,row,f,z,t,d,pre)[0]['action'],10)
        o,n=override(pre,natural,row,f,z,t,d,14)
        self.assertEqual(n['chosen'],14);self.assertIn('0:6',o.pending)
        self.assertEqual(o.last_raid['0:6'],1)
        pre=dump(p);natural=p.choose(row,h,z,t,f,d,base)
        self.assertEqual(category(natural),'raid')
        o,n=override(pre,natural,row,f,z,t,d,11)
        self.assertEqual(n['chosen'],11);self.assertNotIn('0:6',o.pending)
    def test_forced_return(self):
        p=make_strategy('team',0);p.choose(*setup());p.choose(*setup())
        row,h,z,t,f,d,base=setup(round=2,angel_hex=13)
        pre=dump(p);natural=p.choose(row,h,z,t,f,d,base)
        self.assertEqual(category(natural),'return')
        o,n=override(pre,natural,row,f,z,t,d,12)
        self.assertIn('0:6',o.pending);self.assertEqual(o.withdraw_intent['0:6'],[15])
if __name__=='__main__':unittest.main()
