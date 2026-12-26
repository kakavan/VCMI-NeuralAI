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
    def test_native_reseed_contract(self):
        plan={'reseed':950101,'turn':2}
        good={'CASTLE_RESEED':'950101','CASTLE_RESEED_TURN':'2'}
        O.W.check_reseed_env(plan,good)
        for bad in ({},{'CASTLE_RESEED':'950101'},{**good,'CASTLE_RESEED_TURN':'1'},{**good,'CASTLE_RESEED':'950102'}):
            with self.assertRaises(ValueError):
                O.W.check_reseed_env(plan,bad)
        O.W.check_reseed_env({'reseed':None,'turn':1},{})
        with self.assertRaises(ValueError):
            O.W.check_reseed_env({'reseed':None,'turn':1},good)
    def test_job_environment(self):
        import tempfile
        from pathlib import Path
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as td:
            out=Path(td);(out/'plans').mkdir()
            a=SimpleNamespace(out=out,weight=out/'weight.json',review=out/'review')
            root={'id':'O01','turn':2,'source_seed':2400501}
            j=O.job(a,root,874,950101,'greedy005','branch')
            self.assertEqual(j['env']['CASTLE_RESEED'],'950101')
            self.assertEqual(j['env']['CASTLE_RESEED_TURN'],'2')
            j=O.job(a,root,874,None,'greedy005','capture')
            self.assertNotIn('CASTLE_RESEED',j['env'])
            self.assertNotIn('CASTLE_RESEED_TURN',j['env'])
if __name__=='__main__':unittest.main()
