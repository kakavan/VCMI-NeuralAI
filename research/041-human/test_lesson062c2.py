#!/usr/bin/env python3
import unittest
from lesson062c2 import ROOT_SPECS,SEEDS
from ranged002_state import category
class Tests(unittest.TestCase):
    def test_schedule(self):
        self.assertEqual(len(set(ROOT_SPECS)),6)
        self.assertEqual(len(set(SEEDS)),8)
        self.assertEqual(sum(step==2 for _,step in ROOT_SPECS),2)
    def test_categories(self):
        for reason,expected in [('raid_wait','wait'),('raid_shooter','raid'),('tempo_wait','wait')]:
            self.assertEqual(category(dict(reason=reason)),expected)
if __name__=='__main__':unittest.main()
