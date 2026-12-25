import unittest
from champion052 import audit, HASHES, SEEDS, OPPONENTS

class Tests(unittest.TestCase):
    def setUp(self):
        self.z = dict(weights_sha256={n+'/A': h for n,h in HASHES.items()}, seeds=SEEDS, reference='g20', initial_mismatch_seeds=[], primary_comparisons=[dict(candidate='cold18', reference='g20', team='A', verdict='BETTER')], battles=[dict(candidate=n,team='A',opponent=o,seed=s,side=k,status='COMPLETE') for n in HASHES for o in OPPONENTS for s in SEEDS for k in (0,1)])
    def test_complete(self):
        self.assertEqual(audit(self.z)['terminal'],192)
    def test_missing(self):
        self.z['battles'].pop()
        with self.assertRaises(ValueError):audit(self.z)
    def test_cap(self):
        self.z['battles'][0]['status']='ROUND_LIMIT'
        with self.assertRaises(ValueError):audit(self.z)
        self.z['primary_comparisons'][0]['verdict']='INCONCLUSIVE'
        self.assertEqual(audit(self.z)['capped'],1)
    def test_hash(self):
        self.z['weights_sha256']['g20/A']='wrong'
        with self.assertRaises(ValueError):audit(self.z)
if __name__=='__main__':unittest.main()
