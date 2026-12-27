#!/usr/bin/env python3
import unittest
from snapshot061b import select_actions
class Tests(unittest.TestCase):
    def test_select(self):
        m=dict(legal_ids=[9,7,5,4,3,2,1],action_types={'9':4,'7':0,'5':2,'4':2,'3':1,'2':3,'1':4})
        self.assertEqual(select_actions(m,9),[9,7,3,4])
    def test_missing(self):
        m=dict(legal_ids=[9,7],action_types={'9':4,'7':0})
        self.assertEqual(select_actions(m,9),[9,7])
        with self.assertRaises(ValueError):select_actions(m,7)
if __name__=='__main__':unittest.main()
