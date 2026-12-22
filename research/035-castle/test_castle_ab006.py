import unittest
import numpy as np
from castle_ab006 import append_experience, batch_score


class Tests(unittest.TestCase):
    def test_isolation(self):
        old = (np.zeros((2, 3)), np.zeros((2, 10)), np.array(['g0', 'g1']))
        x = np.arange(12).reshape(4, 3)
        y = np.arange(40).reshape(4, 10)
        g = np.array(['a1', 'b1', 'a2', 'b2'])
        owners = np.array(['A', 'B', 'A', 'B'])
        a = append_experience(old, x, y, g, owners, 'A', bootstrap=2, cap=3)
        b = append_experience(old, x, y, g, owners, 'B', bootstrap=2, cap=4)
        self.assertEqual(a[2].tolist(), ['g0', 'g1', 'a2'])
        self.assertEqual(b[2].tolist(), ['g0', 'g1', 'b1', 'b2'])
        self.assertEqual(old[2].tolist(), ['g0', 'g1'])
        with self.assertRaises(ValueError):
            append_experience(old, x, y, g, np.array(['A']*4), 'A', bootstrap=2)

    def test_balanced_results(self):
        rows = [dict(seed=i, case=f'{i}-baseline', left='A' if i%2==0 else 'B', right='B' if i%2==0 else 'A', winner=i%2, loss_pct=[20,100] if i%2==0 else [100,20]) for i in range(8)]
        rows.append(dict(rows[0], case='0-control'))
        r = batch_score({'rows':rows})
        self.assertEqual(r['A']['wins'], 8)
        self.assertEqual(r['B']['wins'], 0)
        self.assertEqual(r['A']['own_loss_mean_pp'], 20)
        rows[0]['left'], rows[0]['right'] = 'B', 'A'
        with self.assertRaises(ValueError):batch_score({'rows':rows})


if __name__ == '__main__': unittest.main()
