#!/usr/bin/env python3
import unittest
import snapshot003 as S
class Tests(unittest.TestCase):
    def test_menu(self):
        m=dict(legal_ids=[11,12,13,14,15],action_types={'11':3,'12':0,'13':2,'14':2,'15':4})
        self.assertEqual(S.pick_menu(m,[11,12]),[11,12,13,15])
    def test_bad_menu(self):
        with self.assertRaises(ValueError):S.pick_menu(dict(legal_ids=[1,2],action_types={'1':3,'2':0}),[1,2])
    def test_summary(self):
        p=dict(id='r',menu=[1,2],baseline=1)
        rows=[dict(root_id='r',action=a,seed=s,policy=k,pre_action_rng=str(s),enemy_loss=.5+.1*(a-1),own_loss=.5-.1*(a-1),win=a-1)
              for a in p['menu'] for s in S.SEEDS for k in S.POLICIES]
        z=S.summarize([p],rows)[0];self.assertEqual(len(z['pairs']),8);self.assertAlmostEqual(z['mean']['enemy_gain'],10)
        rows[-1]['pre_action_rng']='bad'
        with self.assertRaises(ValueError):S.summarize([p],rows)
if __name__=='__main__':unittest.main()
