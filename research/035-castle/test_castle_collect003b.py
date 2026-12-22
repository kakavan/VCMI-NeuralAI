import unittest
from castle_collect003b import pick_roots


class Tests(unittest.TestCase):
    def rows(self):
        return [dict(turn=i, side=(i-1)%2, round=1 if i<=4 else 2,
                     legal_ids=list(range(6)), chosen=3,
                     action_types={'0':0,'1':1,'2':2,'3':3,'4':4,'5':3})
                for i in range(1,9)]

    def test_strata(self):
        rows=self.rows()
        roots, missing=pick_roots(rows,350007)
        self.assertEqual(len(roots),6)
        self.assertFalse(missing)
        self.assertEqual(len({r['turn'] for r in roots}),6)
        self.assertEqual(roots[0]['turn'],1)
        for r in roots:
            self.assertEqual(set(r['actions']),set(range(6)))
            self.assertEqual(r['actions'][0],3)
            if r['mode']=='later': self.assertGreaterEqual(rows[r['turn']-1]['round'],2)
        self.assertEqual(pick_roots(rows,350007),(roots,missing))

    def test_missing(self):
        rows=self.rows()[:2]
        roots,missing=pick_roots(rows,1)
        self.assertEqual(len(roots),2)
        self.assertEqual(len(missing),4)


if __name__=='__main__':unittest.main()
