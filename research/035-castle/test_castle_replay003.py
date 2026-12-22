import unittest
from castle_replay003 import replay_action, pick_roots, intervals

class Tests(unittest.TestCase):
    def rows(self):
        return [dict(turn=i, side=(i-1)%2, values=[500-10*(i-1),500-20*(i-1)],
                     legal_ids=[1,2,3,4], action_types={'1':0,'2':2,'3':3,'4':3},
                     chosen=3, graph_sha256='raw', canonical_sha256=str(i)) for i in range(1,5)]
    def test_prefix(self):
        rows=self.rows();r=dict(rows[0],graph_sha256='other',chosen=2)
        self.assertEqual(replay_action(r,rows,2,1),3)
        self.assertEqual(replay_action(rows[1],rows,2,1),1)
        with self.assertRaises(ValueError):replay_action(dict(r,canonical_sha256='bad'),rows,2,1)
        with self.assertRaises(ValueError):replay_action(rows[1],rows,2,9)
    def test_roots(self):
        self.assertEqual([x['side'] for x in pick_roots(self.rows())],[0,1])
        self.assertEqual(pick_roots(self.rows())[0]['actions'],[3,4,2,1])
    def test_intervals(self):
        z=intervals(self.rows(),[100,0],2)
        self.assertEqual(z['interval_loss_pct']['1'],[4,2])
        self.assertEqual(z['interval_loss_pct']['5'],[96,78])
        self.assertEqual(z['terminal_loss_pct'],[100,80])
if __name__=='__main__':unittest.main()
