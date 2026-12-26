#!/usr/bin/env python3
import unittest
import snapshot001_worker as W
import snapshot001 as S
class Tests(unittest.TestCase):
    def test_alternate(self):
        self.assertEqual(W.alternate([4,3,2],{'4':3,'3':2,'2':0},4),2)
        self.assertEqual(W.alternate([4,3],{'4':3,'3':2},4),3)
        with self.assertRaises(ValueError):W.alternate([4],{'4':3},4)
    def test_exact_record(self):
        r=dict(step=1,side=0,serial=1,request_sha256='a',actor='0:6',round=1,values=[500,500],chosen=3,action={})
        W.check_record(r,r)
        W.check_record(dict(r,chosen=4),r,True)
        with self.assertRaises(ValueError):W.check_record(dict(r,chosen=4),r)
        with self.assertRaises(ValueError):W.check_record(dict(r,request_sha256='b'),r,True)
    def test_adapter(self):
        self.assertTrue(callable(W.adapted_cold()))
    def test_cold_pair_contract(self):
        m=dict(root_request_sha256='root',step=12);rows=[]
        for variant in ('base','alternative'):
            for seed in (0,*S.SEEDS,S.SEEDS[0]):
                rows.append(dict(variant=variant,seed=seed,executed=50,decision_sha256=variant,native_sha256=variant,
                    terminal=[variant],root_post={},pre_action_rng=str(seed),reseed={'seed':seed},roll={},snapshot_sha256='root',
                    bootstrap_actions=0,prefix_omitted=11))
        S.compare_cold(rows,m)
        rows[-1]['decision_sha256']='corrupt'
        with self.assertRaises(ValueError):S.compare_cold(rows,m)
if __name__=='__main__':unittest.main()
