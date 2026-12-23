import unittest
import numpy as np
from continuation051 import choose

class Tests(unittest.TestCase):
    def setUp(self):
        self.row = dict(legal_ids=[3,2,1],round=1,values=[500,500])
        self.z = np.zeros((3,10))
        self.z[:,8] = [.5,.48,.45]
        self.z[:,9] = [.4,.2,.1]
        self.original = lambda *args: 3
    def test_margin(self):
        self.assertEqual(choose(self.original,self.row,[],self.z,{}),2)
    def test_round_guard(self):
        self.row['round']=18
        self.assertEqual(choose(self.original,self.row,[],self.z,{}),3)
    def test_stagnation(self):
        self.assertEqual(choose(self.original,self.row,[self.row]*8,self.z,{}),3)
    def test_tie(self):
        self.z[:,8]=.5
        self.z[:,9]=.1
        self.assertEqual(choose(self.original,self.row,[],self.z,{}),1)
    def test_nonfinite(self):
        self.z[0,8]=np.nan
        with self.assertRaises(ValueError):
            choose(self.original,self.row,[],self.z,{})
if __name__=='__main__':unittest.main()
