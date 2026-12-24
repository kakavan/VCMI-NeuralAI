import unittest
from night_rank import select

class Tests(unittest.TestCase):
    def setUp(self):
        names=['baseline']+[f'{k}{n}' for n in (12,18,24,30) for k in ('cold','warm')]
        seeds=list(range(8));rows=[]
        for c in names:
            for t in ('A','B'):
                for o in ('attack_first','retaliation_aware','frozen'):
                    for s in seeds:
                        for k in (0,1):
                            rows.append(dict(candidate=c,team=t,opponent=o,seed=s,side=k,status='COMPLETE',enemy_loss=60+(5 if c=='warm12' and t=='A' else 3 if c=='cold18' and t=='B' else 0),own_loss=40))
        self.r=dict(seeds=seeds,candidates=dict.fromkeys(names),initial_mismatch_seeds=[],battles=rows)
    def test_select(self):
        self.assertEqual(select(self.r)[0],{'A':'warm12','B':'cold18'})
    def test_cap(self):
        for x in self.r['battles']:
            if x['candidate']=='warm12':x['status']='ROUND_LIMIT'
        self.assertEqual(select(self.r)[0],{'B':'cold18'})
    def test_missing(self):
        with self.assertRaises(AssertionError):select(dict(self.r,battles=self.r['battles'][:-1]))
if __name__=='__main__':unittest.main()
