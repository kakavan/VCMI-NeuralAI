import unittest
from resume051 import validate_rows

class Tests(unittest.TestCase):
    def setUp(self):
        self.jobs=[dict(pilot=[2,1],ids=[1,2,3,4]),dict(pilot=[5],ids=[5,6])]
        self.rows=[dict(root=0,phase=p,action=a,result=a) for p,ids in [('pilot',[1,2]),('repeat',[2,1]),('screen',[4,3])] for a in ids]
    def check(self, rows):
        return validate_rows(self.jobs,rows,lambda r,j:None,lambda z:z)
    def test_partial(self):
        self.assertEqual(self.check(self.rows[:5]),{(r['root'],r['phase'],r['action']) for r in self.rows[:5]})
    def test_empty(self):
        self.assertEqual(self.check([]),set())
    def test_duplicate(self):
        with self.assertRaises(ValueError):self.check([self.rows[0]]*2)
    def test_wrong_phase(self):
        with self.assertRaises(ValueError):self.check(self.rows[2:])
    def test_repeat(self):
        rows=[*self.rows[:2],dict(self.rows[2],result=9)]
        with self.assertRaises(ValueError):self.check(rows)
    def test_skip(self):
        with self.assertRaises(ValueError):self.check(self.rows[:1]+self.rows[2:])
    def test_full(self):
        rows=self.rows+[dict(root=1,phase=p,action=a,result=a) for p,a in [('pilot',5),('repeat',5),('screen',6)]]
        self.assertEqual(len(self.check(rows)),9)
if __name__=='__main__':unittest.main()
