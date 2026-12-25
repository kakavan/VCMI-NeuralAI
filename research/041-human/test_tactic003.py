#!/usr/bin/env python3
"""Fast source-independent smoke checks; no game, model or Qwen startup."""
import collections
import unittest
import numpy as np
import tactic003 as N
import tactic002 as T

class Tests(unittest.TestCase):
    def test_seed_balance(self):
        for series in (1,2,50):
            rule=N.configure(series)
            self.assertEqual(len(T.SOURCE_SEEDS),128)
            self.assertEqual(len(set(T.SOURCE_SEEDS+T.EXAM_SEEDS+rule+T.CONT_SEEDS)),164)
            counter=collections.Counter()
            for s in T.SOURCE_SEEDS:
                i=s-T.SOURCE_SEEDS[0]
                split='test' if i%8 in (3,6) else 'train'
                counter[split,i%2]+=1
            self.assertEqual(counter, {('train',0):48,('train',1):48,('test',0):16,('test',1):16})
    def test_targeted_menu(self):
        names=('melee_threat_value','shoot_threat_value','wait_tempo','cheap_attacker_ratio','target_value',
               'potential_followup_allies','followup_acts_after_actor','near_ally_value','shooter_cover_gain')
        idx={k:i for i,k in enumerate(names)}
        ids=[11,12,13,14,15,16]
        row={'legal_ids':ids,'chosen':14,'action_types':dict(zip(map(str,ids),(0,1,2,3,3,4))),
             'tactical':np.arange(len(ids)*len(names),dtype=float).reshape(len(ids),len(names)).tolist(),
             'forecast':np.zeros((len(ids),10)).tolist(),'turn':2,'round':1,'side':0}
        for st in N.STRATA:
            selected=N.menu(row,idx,st,2300501)
            self.assertEqual(len(set(selected)),4)
            self.assertEqual(selected[0],14)
            self.assertTrue(set(selected)<=set(ids))
            self.assertTrue(np.isfinite(N.root_score(row,idx,st)))
            self.assertEqual(selected,N.menu(row,idx,st,2300501))
        self.assertIn(11,N.menu(row,idx,'tempo',2300501))
        self.assertIn(13,N.menu(row,idx,'tempo',2300501))
    def test_metric_no_missing_as_zero(self):
        block={'rows':[{'action':1,'status':'COMPLETE','loss':[10,20],'actor_metric':{}} for _ in range(8)]}
        m=N.metrics(block,1)
        self.assertIsNone(m['actor_quantity_loss'])
        self.assertEqual(m['enemy'],20)

if __name__=='__main__':unittest.main()
