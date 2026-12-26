#!/usr/bin/env python3
import unittest
from unittest.mock import patch
from ranged007_policy import CONTEXTS,ANCHORS,FACTORS,BITS,masks,seeds,primary_mask,candidate
from ranged007_stats import summarize
class Test(unittest.TestCase):
    def test_schedule(self):
        self.assertEqual(len(set(CONTEXTS)),8)
        self.assertEqual(sum(len(seeds(c))*len(masks(c)) for c in CONTEXTS),360)
        self.assertEqual(sum(len(masks(c))*2 for c in ANCHORS),18)
        self.assertEqual({s for c in CONTEXTS for s in seeds(c)},set(range(995101,995117)))
    def test_no_opponent_tuning(self):
        for c in CONTEXTS:
            with patch('ranged007_policy.original',return_value=9) as f:
                self.assertEqual(candidate('cover',c,{}, {'side':c[2]}, {},[],[]),9)
                self.assertEqual(f.call_args.args[1],ANCHORS[c[2]])
    def rows(self):
        out=[]
        for c in CONTEXTS:
            for s in seeds(c):
                for m in masks(c):
                    # Only joint candidate reduces losses; other factors alone tie.
                    own=.7-(.1 if m==primary_mask(c) else 0)
                    out.append(dict(attacker=c[0],defender=c[1],focal_side=c[2],seed=s,mask=m,pre_action_rng=str(s),
                        metrics={str(c[2]):dict(enemy_loss=1.,own_loss=own,win=1,own_shooter_remaining=.2)},
                        factors={f:dict(status='applied' if m&BITS[f] else 'disabled') for f in FACTORS}))
        return out
    def test_gates(self):
        rows=self.rows();r=summarize(rows,draws=40)
        self.assertEqual(sum(x['anchor_replication_gate'] is True for x in r),2)
        self.assertEqual(sum(x['anchor_replication_gate'] is None for x in r),6)
        self.assertTrue(all(x['descriptive_transfer_screen'] for x in r))
        self.assertTrue(all(abs(x['interaction']['own_loss']['mean']+10)<1e-8 for x in r))
        c=ANCHORS[0]
        for x in rows:
            if (x['attacker'],x['defender'],x['focal_side'])==c and x['mask']==primary_mask(c):
                x['factors']['cover']['status']='unavailable'
        r=summarize(rows,draws=40)
        self.assertFalse(next(x for x in r if (x['attacker'],x['defender'],x['focal_side'])==c)['anchor_replication_gate'])
        with self.assertRaises(ValueError):summarize(rows[:-1],draws=40)
if __name__=='__main__':unittest.main()
