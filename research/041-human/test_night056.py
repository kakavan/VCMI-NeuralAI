#!/usr/bin/env python3
import unittest
from night056_policy import Unified,allocate,footprints
from unittest.mock import patch
from types import SimpleNamespace
from tempfile import TemporaryDirectory
from pathlib import Path
from night056 import resource, GIB
from test_ranged001 import setup
from night056_stats import *
class Tests(unittest.TestCase):
    def test_actual_disk_reserve(self):
        with TemporaryDirectory() as tmp:
            a=SimpleNamespace(out=Path(tmp)/'run',workers=12)
            a.out.mkdir()
            with patch('night056.Path.read_text',return_value='MemAvailable: 60000000 kB\n'),patch('night056.shutil.disk_usage',return_value=SimpleNamespace(free=11*GIB)),patch('night056.subprocess.check_output',return_value=b'214748364800 run\n'):
                # 200 GiB already occupied by the run, but 11 GiB still free:
                # no legacy 100 GiB cap or floor.
                self.assertEqual(resource(a,True),200*GIB)
                (a.out/'STOP').touch()
                with self.assertRaisesRegex(ValueError,'STOP'):resource(a)
                (a.out/'STOP').unlink()
            with patch('night056.shutil.disk_usage',return_value=SimpleNamespace(free=9*GIB)):
                with self.assertRaisesRegex(ValueError,'disk reserve'):resource(a)
    def test_schedule(self):
        self.assertEqual(len(A_CELLS),39)
        self.assertEqual(len(A_CELLS)*len(A_SEEDS),2496)
        self.assertEqual(len(b_cells('g'))*len(B_SEEDS),3952)
        self.assertEqual(len(b_cells('sf'))*len(B_SEEDS),3120)
        self.assertFalse(set(A_SEEDS)&set(B_SEEDS))
    def test_aliases(self):
        for name in VARIANTS:
            u=Unified((name,'team'),(True,False))
            self.assertEqual(u.p.names,('ranged','team'))
            self.assertEqual(u.modes[0],name)
    def test_selection(self):
        v={k:dict(eligible=True,improved=2,mean_own_delta=-1.) for k in VARIANTS}
        self.assertEqual(select(v),'g')
        v['g']['eligible']=False;self.assertEqual(select(v),'sf')
        for x in v.values():x['eligible']=False
        self.assertIsNone(select(v))
    def fixture(self,actor='0:5',spent=False):
        row,h,z,t,f,d,b=setup(actor=actor,own=False,enemy=False)
        f['stacks'].append(dict(id='0:2',hexes=[17],stats=[50,25,25,0,9,3,'WAR']))
        for v in f['stacks']:
            v['can_retaliate']=not spent
            v['unlimited_retaliation']=False
        return row,h,z,t,f,d,11
    def planned(self):
        return dict(action=14,target='1:6',actor='0:5',round=1,assignment=[dict(actor='0:2',hexes=[13])])
    def test_ablation_start_and_followup(self):
        # The mocked selection isolates the mode/arbitration state machine.
        # Actual plan-candidate geometry is tested separately and in native smoke.
        for mode in ('sf','s','f','g'):
            u=Unified((mode,'base'),(True,False))
            plan=self.planned()
            if mode=='f':plan['action']=11
            with patch('night056_policy.plan_candidate',return_value=plan) as p:
                n=u.choose(*self.fixture())
                self.assertEqual(n['plan_event'],'h2_start')
                self.assertEqual(p.call_args.kwargs['restrict'],11 if mode=='f' else None)
                self.assertEqual(n['chosen'],11 if mode=='f' else 14)
            with patch('night056_policy.footprints',return_value=[(13,)]):
                n=u.choose(*self.fixture('0:2',True))
            self.assertEqual(n['chosen'],11 if mode=='s' else 14)
            self.assertEqual(n['plan_event'],None if mode=='s' else 'h2_followup')
    def test_g_cancel(self):
        u=Unified(('g','base'),(True,False))
        u.plans['0']=self.planned()
        with patch('night056_policy.footprints',return_value=[]),patch('night056_policy.plan_candidate',return_value=None):
            n=u.choose(*self.fixture('0:2',True))
        self.assertIsNone(n['plan_after']['0'])
        self.assertIsNotNone(n['plan_cancelled'])
        self.assertEqual(n['chosen'],11)
    def test_spatial(self):
        self.assertEqual(len(allocate([('a',[(1,2)]),('b',[(2,3)])])),1)
        self.assertEqual(len(allocate([('a',[(1,2)]),('b',[(3,4)])])),2)
if __name__=='__main__':unittest.main()
