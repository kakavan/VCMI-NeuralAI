#!/usr/bin/env python3
import unittest
import native_research_r1 as R
class Tests(unittest.TestCase):
    def test_initial_paths(self):
        ids=[10,11,12,13,14,15,16]
        t={str(i):k for i,k in zip(ids,[3,0,1,2,2,2,3])}
        self.assertEqual(R.initial_paths(ids,t,10),[10,11,12,13,14,16])
        with self.assertRaises(ValueError):R.initial_paths(ids[:-1],t,10)
    def test_menu(self):
        m=dict(chosen=10,legal_ids=[10,11,12,13,14],action_types={'10':3,'11':0,'12':2,'13':3,'14':2})
        self.assertEqual(R.menu(m),[10,11,12,13])
        m=dict(chosen=10,legal_ids=[10,11,12,13],action_types={str(i):2 for i in [10,11,12,13]})
        self.assertEqual(R.menu(m),[10,11,12,13])
        m['legal_ids']=[10,11]
        with self.assertRaises(ValueError):R.menu(m)
if __name__=='__main__':unittest.main()
