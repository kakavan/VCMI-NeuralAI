#!/usr/bin/env python3
import unittest
from lesson062c1 import ROOT_IDS,SEEDS
from snapshot061_state import restore_state
from ranged002_state import category
class Tests(unittest.TestCase):
    def test_schedule(self):
        self.assertEqual(len(ROOT_IDS),4)
        self.assertEqual(len(set(SEEDS)),8)
    def test_return_categories(self):
        for reason in ('raid_return_home','raid_return_partial','tempo_return_home','tempo_return_partial'):
            self.assertEqual(category(dict(reason=reason)),'return')
        self.assertIsNone(category(dict(reason='shoot')))
if __name__=='__main__':unittest.main()
