import unittest
from rollout_policy027 import choose, POLICIES, SEEDS

class PolicyTests(unittest.TestCase):
    def test_legal_deterministic(self):
        for p in POLICIES:
            for s in SEEDS:
                for step in range(12,40):
                    k={10:0,20:2,30:3,40:4}
                    x=choose(list(k),k,p,s,step)
                    self.assertIn(x,k)
                    self.assertEqual(x,choose(list(reversed(k)),k,p,s,step))
                    if p=="attack_first": self.assertIn(x,(30,40))
    def test_attack_fallback(self):
        k={1:0,2:1,3:2}
        for s in SEEDS:
            self.assertEqual(choose(list(k),k,"uniform",s,12),choose(list(k),k,"attack_first",s,12))
    def test_bad_input(self):
        for ids,k in [([] ,{}),([1,1],{1:2}),([1],{2:3})]:
            with self.assertRaises(ValueError):
                choose(ids,k,"uniform",SEEDS[0],12)
    def test_diversity(self):
        k={i:2 for i in range(25)}
        self.assertGreater(len({choose(list(k),k,"uniform",s,12) for s in SEEDS}),1)

if __name__=="__main__":
    unittest.main()
