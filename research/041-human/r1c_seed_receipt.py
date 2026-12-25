"""Independent arithmetic and state checks for native reseed receipts."""
MASK = (1 << 64) - 1
DOMAINS = {'goodMorale': 1, 'badMorale': 2, 'goodLuck': 3, 'badLuck': 4, 'combatAbility': 5}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def derive(seed, domain=0, actor=0):
    require(0 < seed < 2147483647, 'seed range')
    z = ((seed << 32) ^ (domain << 24) ^ (actor & 0xffffffff)) & MASK
    z = (z + 0x9e3779b97f4a7c15) & MASK
    z = ((z ^ (z >> 30)) * 0xbf58476d1ce4e5b9) & MASK
    z = ((z ^ (z >> 27)) * 0x94d049bb133111eb) & MASK
    z ^= z >> 31
    return 1 + z % 2147483646


def verify(seed, rng):
    global_seed = derive(seed)
    require(rng['global_seed'] == global_seed and int(rng['global_after']) == global_seed,
            'incorrect global seed or state')
    require(rng['global_before'] != rng['global_after'], 'unchanged global state')
    seen = set()
    for stream in rng['existing_streams']:
        name, actor = stream['stream'], stream['actor']
        require(name in DOMAINS and isinstance(actor, int), 'stream identity')
        key = name, actor
        require(key not in seen, 'duplicate stream')
        seen.add(key)
        wanted = derive(seed, DOMAINS[name], actor)
        require(stream['seed'] == wanted and int(stream['after']) == wanted, 'incorrect stream seed or state')
        require(stream['before'] != stream['after'], 'unchanged stream state')
        require(stream['bias_before'] == stream['bias_after'], 'changed accumulated bias')


if __name__ == '__main__':
    import copy
    import unittest

    class TestReceipt(unittest.TestCase):
        def setUp(self):
            self.seed = 910001
            g = derive(self.seed)
            s = derive(self.seed, 5, 12)
            self.receipt = dict(global_seed=g, global_before='1', global_after=str(g),
                                existing_streams=[dict(stream='combatAbility', actor=12,
                                                       seed=s, before='2', after=str(s),
                                                       bias_before=-10, bias_after=-10)])

        def test_gym_reference(self):
            self.assertEqual([derive(s) for s in range(900001, 900005)],
                             [890477211, 1995221792, 770122333, 850669806])

        def test_pilot_seeds(self):
            self.assertEqual([derive(s) for s in range(910001, 910005)],
                             [131633909, 491741930, 701280135, 1878167401])

        def test_valid(self):
            verify(self.seed, self.receipt)

        def test_mutated_global(self):
            for k, v in [('global_seed', 2), ('global_after', '3'), ('global_before', self.receipt['global_after'])]:
                bad = copy.deepcopy(self.receipt)
                bad[k] = v
                with self.assertRaises(ValueError):
                    verify(self.seed, bad)

        def test_mutated_stream(self):
            for k, v in [('seed', 2), ('after', '3'), ('bias_after', 0), ('stream', 'unknown'), ('actor', 13)]:
                bad = copy.deepcopy(self.receipt)
                bad['existing_streams'][0][k] = v
                with self.assertRaises(ValueError):
                    verify(self.seed, bad)

        def test_duplicate(self):
            self.receipt['existing_streams'] *= 2
            with self.assertRaises(ValueError):
                verify(self.seed, self.receipt)

    unittest.main()
