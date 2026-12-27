#!/usr/bin/env python3
import unittest
from ranged_def_diag003 import summarize_pairs
def row(seed,mode,win,loss):
    return dict(seed=seed,mode=mode,base_win=False,candidate_win=win,
                own_delta_pp=loss-100,base_own_loss_pp=100,candidate_own_loss_pp=loss,
                candidate_enemy_loss_pp=90,shooter_delta_pp=0,prefix=30,kind='identical',
                first=None,candidate_overrides=[],candidate_opening=dict(round_starts=[]))
class TestCohorts(unittest.TestCase):
    def test_zero_shooters_does_not_hide_wins(self):
        s=summarize_pairs([row(1,'safe',True,90),row(2,'safe',False,100)])['safe']
        self.assertEqual(s['wins']['seeds'],[1])
        self.assertEqual(s['losses']['seeds'],[2])
        self.assertEqual(s['own_loss_improved']['pairs'],1)
        self.assertEqual(s['own_loss_same']['pairs'],1)
        self.assertEqual(s['win_transitions'],{'0->1':1,'0->0':1})
        self.assertEqual(s['shooter_delta_pp_mean'],0)
    def test_empty(self):
        s=summarize_pairs([])['safe']
        self.assertEqual(s['wins']['pairs'],0)
        self.assertIsNone(s['wins']['mean_own_loss_pp'])
if __name__=='__main__':unittest.main()
