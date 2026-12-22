import unittest
from castle_protocol import initial_observation, TerminalHandoff


class FakeConnector:
    def connect_as(self, role):
        return {"role": role}

    def reset(self):
        raise AssertionError("initial reset forbidden")


class FakeEnv:
    role = "defender"
    connector = FakeConnector()

    def filter_obs(self, obs):
        return dict(obs, filtered=True)


class ProtocolTests(unittest.TestCase):
    def test_initial(self):
        self.assertEqual(initial_observation(FakeEnv()), {"role": "defender", "filtered": True})

    def test_terminal_orders(self):
        for sides in ((0, 1), (1, 0)):
            h = TerminalHandoff()
            persisted = []
            for i, side in enumerate(sides):
                self.assertEqual(h.record(side, {"terminal": True, "truncated": False}, lambda: persisted.append(side)), i == 0)
                self.assertEqual(h.done.is_set(), i == 1)
            self.assertEqual(persisted, list(sides))
            self.assertEqual(set(h.ends), {0, 1})

    def test_reject(self):
        h = TerminalHandoff()
        for end in ({"terminal": False, "truncated": False}, {"terminal": True, "truncated": True}):
            with self.assertRaises(ValueError):
                h.record(0, end, lambda: self.fail("persisted invalid terminal"))
        h.record(0, {"terminal": True, "truncated": False}, lambda: None)
        with self.assertRaises(ValueError):
            h.record(0, {"terminal": True, "truncated": False}, lambda: self.fail("persisted duplicate"))
        self.assertFalse(h.done.is_set())

    def test_persistence_failure(self):
        h = TerminalHandoff()
        def fail():
            raise OSError("disk")
        with self.assertRaises(OSError):
            h.record(1, {"terminal": True, "truncated": False}, fail)
        self.assertEqual(h.ends, {})
        self.assertFalse(h.done.is_set())


if __name__ == "__main__":
    unittest.main()
