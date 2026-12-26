#!/usr/bin/env python3
import unittest
from test_ranged001 import setup
from hybrid_r302 import decide,restore_branch,HOME,initial
def fixture(actor='1:6',round=1):
    row,h,z,t,f,d,b=setup(round=round)
    row['side']=1;f['actor']=actor
    for v in f['stacks']:
        v['id']=str(1-int(v['id'][0]))+v['id'][1:]
        if v['id']=='1:6':v['hexes']=HOME[:]
        if v['id']=='1:5':v['id']='1:2'
    for a in f['actions'].values():
        a['actor']=actor
        if a['target']:a['target']=str(1-int(a['target'][0]))+a['target'][1:]
    return row,h,z,t,f,d,b
def record(serial,hybrid):
    return dict(serial=serial,evidence=dict(hybrid=hybrid))
class Test(unittest.TestCase):
    def test_wait_then_raid_and_rewind(self):
        args=fixture();n,a=decide('RANGED-H1',[],*args)
        self.assertEqual(n['reason'],'raid_wait')
        rec=record(1,a)
        n,b=decide('RANGED-H1',[rec],*fixture())
        self.assertEqual(n['reason'],'raid_shooter')
        n,c=decide('RANGED-H1',[],*fixture())
        self.assertEqual(a,c)
        n,d=decide('RANGED-H1',[rec],*fixture())
        self.assertEqual(b,d)
    def test_factor_memory_rewind(self):
        args=list(fixture('1:2'))
        # No natural local melee in fixture, stationary support.
        row,h,z,t,f,d,b=args
        # Prevent local attack; type 3 no longer targets a nearby shooter.
        f['actions']['14']['end_hexes']=[14]
        t=[list(v) for v in t];t[2][8]=1.;args[3]=t
        n,a=decide('RANGED-H1-C',[],*args)
        self.assertIn('cover',a['events_after'])
        rec=record(1,a)
        p,events=restore_branch('RANGED-H1-C',[rec])
        self.assertIn('cover',events)
        self.assertEqual(restore_branch('RANGED-H1-C',[])[1],{})
        with self.assertRaises(ValueError):restore_branch('RANGED-H1-CS',[rec])
if __name__=='__main__':unittest.main()
