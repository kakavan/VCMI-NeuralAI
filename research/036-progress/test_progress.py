import ast
import tempfile
import unittest
from pathlib import Path
import numpy as np

import warmfit as W
from warmfit import T
import exam
from greedy import greedy
import seed_probe
from castle_policy007 import decision
from castle_tactics007 import NAMES


def data(n=400, d=20, seed=1):
    rng = np.random.default_rng(seed)
    x = rng.normal(0, .3, (n, d)).astype(np.float32)
    y = rng.random((n, 10)).astype(np.float32)
    groups = np.array([f'{i:08x}' for i in range(n)])
    return x, y, groups


def same(a, b):
    return all(np.array_equal(u, v) for u, v in zip(a, b))


class Training(unittest.TestCase):
    def test_cold_fit_is_bit_identical_to_original(self):
        x, y, _ = data()
        self.assertTrue(same(T.fit(x, y[:, :2], 7, 3), W.fit_from(x, y[:, :2], 7, None, 3, .002)))

    def test_cold_train_is_bit_identical_to_original(self):
        x, y, g = data()
        a, _ = T.train(x, y, g, 11)
        b = W.train_from(x, y, g, 11)
        self.assertTrue(all(same(a[r], b[r]) for r in a))

    def test_warm_start_keeps_more_of_the_previous_model(self):
        x, y, g = data()
        prev = W.train_from(x, y, g, 1, epochs=3)
        before = {r: [a.copy() for a in w] for r, w in prev.items()}
        warm = W.train_from(x, y, g, 2, prev, W.WARM_EPOCHS, W.WARM_LR)
        cold = W.train_from(x, y, g, 2, epochs=3)
        self.assertTrue(all(same(before[r], prev[r]) for r in prev), 'starting weights must not be modified')
        gap = lambda m: np.abs(T.forecasts(x, m) - T.forecasts(x, prev)).mean()
        self.assertLess(gap(warm), gap(cold))


class Choice(unittest.TestCase):
    def test_greedy_equals_live_decision_without_exploration(self):
        rng = np.random.default_rng(3)
        checked = 0
        for seed in range(300):
            ids = [3, 5, 9, 12]
            row = {'legal_ids': ids, 'action_types': {str(i): k for i, k in zip(ids, (0, 1, 2, 3))},
                   'round': int(rng.integers(1, 25)), 'side': 0, 'local_step': 1,
                   'values': [500, 500], 'tactical': rng.random((4, len(NAMES))).tolist()}
            z = rng.random((4, 10)).astype(np.float32)
            previous = [{'values': [500, 500]}] * int(rng.integers(0, 12))
            action, explore, _, _ = decision(row, previous, seed, z)
            if not explore:
                checked += 1
                self.assertEqual(action, greedy(row, previous, z, np.asarray(row['tactical'], np.float32)))
        self.assertGreater(checked, 200)

    def test_disagreement(self):
        self.assertEqual(seed_probe.disagreement({'a': [1, 2], 'b': [1, 2]}), 0.)
        self.assertEqual(seed_probe.disagreement({'a': [1, 2], 'b': [1, 3]}), .5)


class Exam(unittest.TestCase):
    def jobs(self):
        cands = {n: {t: Path(f'/w/{n}/{t}') for t in W.TEAMS} for n in ('old', 'new')}
        return exam.schedule(cands, {t: Path('/f/' + t) for t in W.TEAMS}, [790001, 790002])

    def test_schedule_is_balanced(self):
        jobs = self.jobs()
        self.assertEqual(len(jobs), 2 * 2 * 3 * 2 * 2)
        self.assertEqual(len({j['id'] for j in jobs}), len(jobs))
        for j in jobs:
            mine = f"model:/w/{j['candidate']}/{j['team']}"
            self.assertEqual((j['left'], j['right'])[j['side']], mine)

    def test_summary_verdicts(self):
        def rows(shift):
            out = []
            for j in self.jobs():
                enemy = 60. + (shift if j['candidate'] == 'new' else 0.)
                out.append(exam.score(j, {'status': 'COMPLETE', 'winner': j['side'],
                                          'loss_pct': [50., enemy] if j['side'] == 0 else [enemy, 50.]}))
            return out
        for shift, verdict in ((10., 'BETTER'), (-10., 'WORSE'), (0., 'INCONCLUSIVE')):
            s = exam.summarize(rows(shift), 'old')
            self.assertEqual({v['verdict'] for v in s['versus_reference']}, {verdict})

    def test_round_limit_is_nobodys_win(self):
        job = self.jobs()[0]
        r = exam.score(job, {'status': 'ROUND_LIMIT', 'winner': None, 'loss_pct': [10., 20.]})
        self.assertEqual((r['win'], r['own_loss'], r['enemy_loss']), (0, 10., 20.))

    def test_lock_refuses_second_holder(self):
        with tempfile.TemporaryDirectory() as d:
            first = exam.exclusive(Path(d) / 'l')
            with self.assertRaises(SystemExit):
                exam.exclusive(Path(d) / 'l')
            first.close()

    def test_seeds_cannot_collide_with_selfplay(self):
        self.assertGreater(min(exam.SEEDS.values()), 390001 + 8 * 40000)

    def test_battle_worker_parses_and_has_no_undefined_names(self):
        path = Path(__file__).with_name('exam_dual.py')
        ast.parse(path.read_text())
        try:
            from pyflakes.api import check
            from pyflakes.reporter import Reporter
        except ImportError:
            self.skipTest('pyflakes not installed')
        import io
        out = io.StringIO()
        check(path.read_text(), str(path), Reporter(out, out))
        self.assertNotIn('undefined name', out.getvalue())


if __name__ == '__main__':
    unittest.main()
