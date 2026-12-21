import unittest
import controller_r1b as m

class ReviewTests(unittest.TestCase):
    def test_revision(self):
        self.assertEqual(m.validate_task(dict(m.APPROVED))["revision"],2)
    def test_stale(self):
        with self.assertRaises(ValueError): m.validate_task(dict(m.APPROVED,revision=1))
    def test_budget(self):
        with self.assertRaises(ValueError): m.validate_task(dict(m.APPROVED,max_new_battles=1))
    def test_ack(self):
        self.assertEqual(m.validate_ack(dict(m.EXPECTED)),m.EXPECTED)
    def test_old_priority(self):
        with self.assertRaises(ValueError): m.validate_ack(dict(m.EXPECTED,priority="battleai_rng_research"))
    def test_changed_facts(self):
        with self.assertRaises(ValueError): m.validate_ack(dict(m.EXPECTED,causal_status="PROVED"))

if __name__=="__main__":
    unittest.main()
