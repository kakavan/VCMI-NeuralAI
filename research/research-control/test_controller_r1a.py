import unittest
import controller_r1a as c

class Gates(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(c.validate_task(dict(c.APPROVED))["expected_runs"],20)
    def test_budget(self):
        with self.assertRaises(ValueError):c.validate_task(dict(c.APPROVED,max_new_battles=1))
    def test_path(self):
        with self.assertRaises(ValueError):c.validate_task(dict(c.APPROVED,archive="../other"))
    def test_unknown_key(self):
        with self.assertRaises(ValueError):c.validate_task(dict(c.APPROVED,shell="ls"))
    def test_classification(self):
        obj=dict(c.CATEGORIES,priority="reproducible_tactics",recommended_action="continue_stupidai")
        self.assertEqual(c.validate_classification(obj),obj)
        with self.assertRaises(ValueError):c.validate_classification(dict(obj,repeatability="PASS"))
    def test_unknown_action(self):
        with self.assertRaises(ValueError):c.validate_classification(dict(c.CATEGORIES,priority="reproducible_tactics",recommended_action="shell"))

if __name__=="__main__":
    unittest.main()
