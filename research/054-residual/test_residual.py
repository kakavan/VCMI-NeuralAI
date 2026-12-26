import unittest
import numpy as np
import residual as R


def root(seed, signal, rng, i=0):
    phi = rng.normal(size=(4, 34))
    u = phi @ signal
    return dict(id=f'{seed}-{i}', team='A', seed=seed, phi=phi, u=u, enemy=u, own=np.zeros(4),
                eligible=True, z=np.zeros((4, 10)), menu=[1, 2, 3, 4])


class ResidualTest(unittest.TestCase):
    def test_zero_weights_and_guard_keep_base(self):
        phi = np.random.default_rng(0).normal(size=(4, 34))
        self.assertEqual(R.choose(np.zeros((5, 34)), phi, 2, range(4)), 2)
        self.assertEqual(R.choose(np.zeros((5, 34)), phi, 2, range(4), tau=0), 2)
        big = np.tile(100 * (phi[1] - phi[2]), (5, 1))
        self.assertEqual(R.choose(big, phi, 2, (1,), guard=True), 2)
        self.assertEqual(R.choose(big, phi, 2, (1,)), 1)

    def test_one_dissenting_member_blocks_override(self):
        phi = np.zeros((2, 34))
        phi[1, 0] = 10
        thetas = np.zeros((5, 34))
        thetas[:, 0] = 1
        self.assertEqual(R.choose(thetas, phi, 0, (1,)), 1)
        thetas[4, 0] = 0
        self.assertEqual(R.choose(thetas, phi, 0, (1,)), 0)

    def test_recovers_signal_and_ignores_dead_columns(self):
        rng = np.random.default_rng(1)
        signal = np.zeros(34)
        signal[0], signal[5] = 3, -2
        roots = [root(s, signal, rng) for s in range(60)]
        for r in roots:
            r['phi'][:, 33] = 7.
        theta = R.ridge(roots, 1)
        self.assertEqual(theta[33], 0)
        np.testing.assert_allclose(theta[[0, 5]], [3, -2], atol=.1)
        out = R.evaluate(roots, R.fold_of(roots))
        self.assertTrue(out['gate_pass'])
        self.assertGreater(out['pair_accuracy'], .9)

    def test_noise_does_not_produce_signal(self):
        rng = np.random.default_rng(2)
        roots = [root(s, np.zeros(34), rng) for s in range(60)]
        for r in roots:
            r['u'] = rng.normal(0, 8, 4)
            r['enemy'] = r['u']
        out = R.evaluate(roots, R.fold_of(roots))
        self.assertLess(out['mse_vs_zero'], .05)

    def test_folds_keep_a_source_battle_together(self):
        roots = [dict(seed=s) for s in (5, 5, 6, 7)]
        self.assertEqual(len(R.fold_of(roots)), 3)


if __name__ == '__main__':
    unittest.main()
