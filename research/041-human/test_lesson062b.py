#!/usr/bin/env python3
import unittest,tempfile
from pathlib import Path
from lesson062b import branch_plan,summarize,save,SEEDS
from prepare_roots_r1b import sha
class Tests(unittest.TestCase):
    def test_schedule_and_pairing(self):
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp);src=d/'control';src.mkdir()
            j=dict(seed=SEEDS[0],phase='control');save(src/'job.json',j)
            root=dict(step=10,actor='1:1',request_sha256='request',baseline=7,baseline_semantics=dict(target='0:4'),menu=[dict(action=7,semantics=dict(target='0:4')),dict(action=8,semantics=dict(target='0:1'))])
            save(src/'root-options.json',[root])
            z=dict(seed=SEEDS[0],lane=str(src),result_sha256='pin',pre_action_rng='rng',metrics={'1':dict(win=0,own_loss=1.,enemy_loss=.5)})
            roots,jobs=branch_plan(SimpleNamespace(out=d),[z])
            self.assertEqual(len(roots),1);self.assertEqual(len(jobs),1)
            self.assertEqual(jobs[0]['intervention']['action'],8)
            alt=dict(z,intervention=jobs[0]['intervention'],metrics={'1':dict(win=1,own_loss=.7,enemy_loss=1.)})
            r=summarize([z],[alt])['rows'][0]
            self.assertEqual(r['win_after'],1);self.assertAlmostEqual(r['own_delta_pp'],-30.)
            alt['pre_action_rng']='different'
            with self.assertRaises(ValueError):summarize([z],[alt])
if __name__=='__main__':unittest.main()
