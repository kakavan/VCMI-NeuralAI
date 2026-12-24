import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
import numpy as np

import common as C
import compare
import confirm
import check_reseed
import engine  # noqa: F401  (import check)
import outcomes as O
import positions
import qwen
import rules
import verify

# confirm_dual imports the native battle worker; stand in for the engine bindings.
for name, attrs in (('vcmi_gym', {}), ('vcmi_gym.envs', {}), ('vcmi_gym.envs.v15', {}),
                    ('vcmi_gym.envs.v15.vcmi_env', {'VcmiEnv': object}),
                    ('vcmi_gym.envs.v15.pyconnector', {'COMBAT_RESULTS': {}, 'MAX_ROUNDS': 30})):
    module = types.ModuleType(name)
    module.__dict__.update(attrs)
    sys.modules.setdefault(name, module)
import confirm_dual  # noqa: E402
import pairs  # noqa: E402


def graph():
    """Smallest V15-shaped state: our unit 0 can wait, move, or hit the enemy unit 1."""
    unit = np.zeros((2, 35), np.float32)
    unit[0, [0, 3]] = .2, 1
    unit[1, [0, 4]] = .3, 1
    adjacent = [(h, h + 1) for h in range(164)]
    edge = lambda pairs_, attrs: {'index': [[a for a, _ in pairs_], [b for _, b in pairs_]], 'attrs': attrs}
    edges = {
        str(('Hex', 'Adjacent', 'Hex')): edge(adjacent, [[]] * len(adjacent)),
        str(('Unit', 'Occupies', 'Hex')): edge([(0, 10), (1, 20)], [[], []]),
        str(('Action', 'EndsAt', 'Hex')): edge([(1, 15), (2, 19)], [[], []]),
        str(('Action', 'By', 'Unit')): edge([(0, 0), (1, 0), (2, 0)], [[], [], []]),
        str(('Player', 'Owns', 'Unit')): edge([(0, 0), (1, 1)], [[], []]),
        str(('Unit', 'IsMeleedBy', 'Action')): edge([(1, 2)], [[0., 1.]]),
        str(('Unit', 'MeleeDmg', 'Unit')): edge([(0, 1)], [[-.1, -.02, -.4, -.1, .08]]),
        str(('Unit', 'IsShotBy', 'Action')): edge([], []),
        str(('Unit', 'ShootDmg', 'Unit')): edge([], []),
    }
    return {'active_action_ids': [0, 1, 2], 'nodes': {'Unit': unit.tolist(), 'Hex': [], 'Action': [[0]] * 3},
            'edges': edges}


def row(**extra):
    base = {'legal_ids': [0, 1, 2], 'action_types': {'0': 0, '1': 2, '2': 3}, 'side': 0, 'round': 2,
            'values': [500, 400], 'slots': {'Qty': [[5] + [0] * 9, [5] + [0] * 9]}}
    base.update(extra)
    return base


def position(i, split='train', battle='b'):
    f = lambda t, adv: {'type': t, 'features': dict({k: 0. for k in C.ACTION_FEATURES}, closing_distance=adv)}
    return {'id': f'p{i}', 'split': split, 'battle': f'{battle}{i}', 'baseline': 0, 'alternatives': [1, 2],
            'context': {'round': 2, 'own_value': 500, 'enemy_value': 500, 'actor_value': .2, 'actor_is_shooter': 0},
            'actions': {'0': f(0, 0.), '1': f(2, .2), '2': f(3, .1)}}


def table(ps, gain=10., seeds=8, eval_gain=None):
    """Recorded action 60% enemy loss, action 1 is `gain` above it on every seed, action 2 below."""
    run = lambda e: {'enemy': e, 'own': 50., 'seconds': 2.}
    block = lambda g: {'0': [run(60. + i) for i in range(seeds)], '1': [run(60. + i + g) for i in range(seeds)],
                       '2': [run(55. + i) for i in range(seeds)]}
    select, evaluation = block(gain), block(gain if eval_gain is None else eval_gain)
    return {p['id']: {'seeds': {b: O.seeds(b, seeds) for b in O.BLOCKS},
                      'actions': {a: {'select': list(select[a]), 'eval': list(evaluation[a])} for a in select}}
            for p in ps}


RULE = {'name': 'advance', 'when': [{'feature': 'round', 'op': '<=', 'value': 5}], 'action_types': [2],
        'require': [], 'prefer': 'closing_distance', 'direction': 'max', 'hypothesis': 'move up'}


class Features(unittest.TestCase):
    def test_named_features_from_decision_state(self):
        z = np.zeros((3, 10), np.float32)
        z[2, 8] = .5
        context, actions = C.features(graph(), row(), z, [0, 1, 2])
        self.assertEqual(context['own_value'], 500)
        self.assertEqual(context['actor_is_shooter'], 0)
        self.assertEqual(set(actions['2']['features']), set(C.ACTION_FEATURES))
        self.assertEqual(actions['2']['features']['exchange_available'], 1)
        self.assertAlmostEqual(actions['2']['features']['defender_self_hp'], .4)
        self.assertEqual(actions['1']['features']['exchange_available'], 0)
        self.assertEqual(actions['2']['features']['pred_enemy_loss'], .5)

    def test_menu_excludes_baseline(self):
        tactical = np.zeros((3, len(C.TACTIC_NAMES)))
        kinds = {0: 0, 1: 2, 2: 3}
        self.assertEqual(sorted(C.menu([0, 1, 2], kinds, tactical, np.zeros((3, 10)), 1)), [0, 2])
        self.assertEqual(C.menu([0], {0: 0}, tactical, np.zeros((1, 10)), 0), [])


class Rules(unittest.TestCase):
    def test_schema_uses_only_known_names_and_validation_is_strict(self):
        self.assertTrue(rules.validate(dict(RULE)))
        for bad in (dict(RULE, extra=1), dict(RULE, prefer='os.system'), dict(RULE, action_types=[9]),
                    dict(RULE, require=[{'feature': 'round', 'op': '<=', 'value': 1}]),
                    dict(RULE, when=[{'feature': 'round', 'op': '!=', 'value': 1}])):
            with self.assertRaises(ValueError):
                rules.validate(bad)

    def test_apply_and_tie_keeps_recorded_action(self):
        p = position(0)
        self.assertEqual(rules.apply(RULE, p['context'], p['actions'], [0, 1, 2]), 1)
        self.assertIsNone(rules.apply(RULE, dict(p['context'], round=9), p['actions'], [0, 1, 2]))
        tie = dict(RULE, action_types=[0, 2, 3], prefer='wait_tempo')
        self.assertEqual(rules.apply(tie, p['context'], p['actions'], [0, 1, 2]), 0)

    def test_verdicts_per_block(self):
        ps = [position(i) for i in range(12)]
        t = table(ps, 10., eval_gain=-10.)
        self.assertEqual(rules.judge(RULE, ps, t, 'select')['verdict'], 'CONFIRMED')
        self.assertEqual(rules.judge(RULE, ps, t, 'eval')['verdict'], 'REFUTED')
        self.assertEqual(rules.judge(RULE, ps[:3], t, 'select')['verdict'], 'INCONCLUSIVE')

    def test_lessons_never_depend_on_eval_seeds_or_test_positions(self):
        ps = [position(0, 'train'), position(1, 'test')]
        with self.assertRaises(ValueError):
            rules.lessons(ps, table(ps))
        clean = table(ps[:1])
        poisoned = table(ps[:1], eval_gain=-40.)
        poisoned['p0']['actions']['1']['eval'] = [None] * 8  # even round limits on eval seeds
        self.assertEqual(rules.lessons(ps[:1], clean), rules.lessons(ps[:1], poisoned))

    def test_lessons_keep_successes_and_failures(self):
        ps = [position(i) for i in range(4)]
        out = rules.lessons(ps, table(ps))
        self.assertEqual({e['evidence'] for e in out['examples']}, {'positive', 'negative'})
        self.assertTrue(out['mean_feature_change_when_reliably_worse'])

    def test_memory_counts_one_position_set_once_and_refuses_held_out_rows(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'm.jsonl'
            entry = {'run': 'r1', 'split': 'train', 'block': 'select', 'rule_id': 'x', 'rule': RULE,
                     'result': {'verdict': 'CONFIRMED', 'applied': 12, 'mean_gain_pp': 3.}}
            path.write_text(''.join(json.dumps(e) + '\n' for e in (entry, entry, dict(entry, run='r2'))))
            self.assertEqual(rules.read_memory(path)[0]['confirmations'], 2)
            for held_out in (dict(entry, split='test'), dict(entry, block='eval')):
                path.write_text(json.dumps(held_out) + '\n')
                with self.assertRaises(ValueError):
                    rules.read_memory(path)


class Outcomes(unittest.TestCase):
    def test_seed_blocks_do_not_overlap(self):
        self.assertFalse(set(O.seeds('select', 64)) & set(O.seeds('eval', 64)))
        self.assertFalse(set(check_reseed.SEEDS) & set(O.seeds('select', 64) + O.seeds('eval', 64)))

    def test_round_limit_removes_the_seed_for_every_action(self):
        entry = table([position(0)])['p0']
        entry['actions']['2']['select'][3] = None
        self.assertEqual(len(O.valid(entry, 'select')), 7)
        self.assertEqual(O.paired(entry, 'select', 1, 0)['seeds'], 7)
        self.assertTrue(O.complete(entry, 'select'))
        entry['actions']['2']['select'][:3] = [None] * 3
        self.assertFalse(O.complete(entry, 'select'))
        self.assertTrue(O.complete(entry, 'eval'))

    def test_stability_and_primary_metric(self):
        entry = table([position(0)])['p0']
        self.assertEqual(O.paired(entry, 'eval', 1, 0)['verdict'], 'positive')
        self.assertEqual(O.paired(entry, 'eval', 2, 0)['verdict'], 'negative')
        runs = entry['actions']['1']['eval']
        for i, r in enumerate(runs):  # large swings, positive mean: not stable
            runs[i] = dict(r, enemy=60. + i + (30. if i % 2 else -25.))
        noisy = O.paired(entry, 'eval', 1, 0)
        self.assertEqual((noisy['verdict'], noisy['better_share']), ('unclear', .5))
        for i, r in enumerate(runs):  # equal enemy loss on every seed: own loss decides
            runs[i] = dict(r, enemy=60. + i, own=40.)
        self.assertEqual(O.paired(entry, 'eval', 1, 0)['verdict'], 'positive')

    def test_best_keeps_recorded_action_unless_strictly_better(self):
        entry = table([position(0)], gain=0.)['p0']
        self.assertEqual(O.best(entry, 'select', [1, 2], 0), 0)


class Selection(unittest.TestCase):
    def test_search_choice_is_judged_on_other_seeds(self):
        ps = [position(0)]
        t = table(ps, 10., eval_gain=-10.)
        search = lambda p, e: [compare.search_choice(p, e)]
        held_out = compare.evaluate(ps, t, search, search_cost=True)
        own = compare.evaluate(ps, t, search, block='select')
        self.assertEqual((own['gain'], held_out['gain']), (10., -10.))
        self.assertEqual(held_out['stable_worse'], 1.)
        self.assertEqual(held_out['search_engine_worker_seconds'], 48.)

    def test_compare_scores(self):
        ps = [position(0)]
        t = table(ps)
        cost = {'p0': {'seconds': 36., 'cpu_seconds': 100.}}
        chosen = compare.evaluate(ps, t, lambda p, e: [1], cost)
        self.assertEqual((chosen['gain'], chosen['improved'], chosen['stable_improvements']), (10., 1., 1.))
        self.assertAlmostEqual(chosen['stable_improvements_per_hour'], 100.)
        uniform = compare.evaluate(ps, t, lambda p, e: p['alternatives'])
        self.assertEqual((uniform['gain'], uniform['improved']), (2.5, .5))
        invalid = compare.evaluate(ps, t, lambda p, e: [None])
        self.assertEqual((invalid['gain'], invalid['invalid']), (0., 1))

    def test_payload_modes(self):
        off = qwen.payload('s', {}, {}, 0)
        on = qwen.payload('s', {}, {}, 512)
        self.assertFalse(off['chat_template_kwargs']['enable_thinking'])
        self.assertNotIn('thinking_budget_tokens', off)
        self.assertEqual((on['thinking_budget_tokens'], on['max_tokens']), (512, 1536))

    def test_split_is_by_battle_and_roughly_40_percent_test(self):
        share = np.mean([positions.split_of(s) == 'test' for s in range(390001, 392001)])
        self.assertTrue(.36 < share < .44)


class Battles(unittest.TestCase):
    BASE = {'battle': '/b', 'policies': ['A', 'B'], 'seed': 1, 'turn': 3, 'baseline': 0,
            'alternatives': [1, 2], 'models': {'A': '/a.json', 'B': '/b.json'}}

    def test_every_action_shares_the_same_reseeds(self):
        jobs = verify.jobs_for([dict(self.BASE, id='x'), dict(self.BASE, id='y', turn=5)], 4, Path('/s.py'))
        self.assertEqual(len(jobs), 2 * 2 * 4 * 3 + 1)
        control = [j for j in jobs if j['id'].startswith('control')]
        self.assertEqual(len(control), 1)
        self.assertNotIn('env', control[0])
        seeds_of = lambda a: {j['env']['CASTLE_RESEED'] for j in jobs if j['id'].startswith(f'x-a{a}-')}
        self.assertEqual(seeds_of(0), seeds_of(1))
        self.assertEqual(len(seeds_of(2)), 8)

    def test_run_without_reseed_receipt_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            case = Path(d)
            (case / 'lifecycle.json').write_text(json.dumps({'round_limit': True, 'seconds': 1}))
            with self.assertRaises(ValueError):
                verify.outcome(dict(self.BASE, id='x'), [], case, 1, 510001)

    def test_verify_requires_a_passed_reseed_check(self):
        with self.assertRaises(ValueError):
            verify.approved(Path('/nonexistent.json'), None)

    def test_confirm_is_paired_on_new_seeds(self):
        seeds = [C.CONFIRM_SEED, C.CONFIRM_SEED + 1]
        jobs = confirm.jobs_for(Path('/r.json'), {'A': '/a', 'B': '/b'}, seeds)
        self.assertEqual(len(jobs), 2 * 2 * 2 * 2)
        plain, ruled = jobs[0], jobs[1]
        self.assertEqual(plain['args'], ruled['args'])
        self.assertNotIn('env', plain)
        self.assertEqual((confirm.CHAMPIONS['A'][0], confirm.CHAMPIONS['B'][0]), (20, 31))

    def test_guard_beats_rule(self):
        z = np.zeros((3, 10), np.float32)
        z[0, 8] = .9
        tactical = np.zeros((3, len(C.TACTIC_NAMES)), np.float32)
        tactical[1, C.TACTIC_NAMES.index('closing_distance')] = .1
        rule = dict(RULE, when=[], action_types=[2])
        late = row(round=20)
        self.assertEqual(confirm_dual.choose(rule, late, [], z, tactical, graph()),
                         confirm_dual._greedy(late, [], z, tactical))

    def test_rule_overrides_greedy_in_a_live_decision(self):
        z = np.zeros((3, 10), np.float32)
        z[0, 8] = .9
        tactical = confirm_dual._tactics(graph(), row())
        rule = dict(RULE, when=[], action_types=[2])
        self.assertEqual(confirm_dual.choose(rule, row(), [], z, tactical, graph()), 1)


class Pairs(unittest.TestCase):
    def test_analysis_pairs_warm_with_cold_of_same_generation(self):
        import exam
        rows = []
        for n in (20, 30):
            for kind, enemy in (('cold', 50.), ('warm', 55. if n == 20 else 45.)):
                for team in 'AB':
                    for seed in (1, 2):
                        rows.append({'candidate': f'{kind}{n}', 'team': team, 'opponent': 'frozen', 'seed': seed,
                                     'side': 0, 'status': 'COMPLETE', 'enemy_loss': enemy})
        result = pairs.analyze({'battles': rows}, exam.interval)
        pooled = [r for r in result if r['generation'] == 'pooled'][0]
        self.assertEqual(pooled['generations_favouring_warm'], '1/2')
        self.assertEqual(pooled['warm_minus_cold_enemy_pp'], 0.)


if __name__ == '__main__':
    unittest.main()
