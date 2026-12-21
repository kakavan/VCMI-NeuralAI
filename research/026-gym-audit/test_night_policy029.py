import unittest
from night_policy029 import allowed_modes, choose_mode, select_root, model_choice, WIDTH, CAP
class Tests(unittest.TestCase):
    def test_coverage(self):
        self.assertEqual([choose_mode(i,"guard") for i in range(4)],["attack","wait","guard","guard"])
        self.assertEqual(choose_mode(3,"bad"),"attack")
    def test_selection(self):
        def d(step,k):return dict(step=step,legal_ids=list(range(len(k))),action_types={str(i):v for i,v in enumerate(k)})
        rows=[{}, {},d(1,[2,3]),{},d(2,[0,2]),{},d(3,[0]*33),{},{}]
        self.assertEqual(select_root(rows,"attack",1)["step"],1)
        self.assertEqual(select_root(rows,"wait",1)["step"],2)
        self.assertIsNone(select_root([{}, {},d(1,[2,2]),{},{}],"attack",1))
    def test_model_gate(self):
        self.assertEqual(model_choice({"next_mode":"wait","reason":"test"},("wait",)),("wait","test"))
        for x in ({"next_mode":"shell","reason":"test"},{"next_mode":"wait","reason":"test","command":"bad"}):
            with self.assertRaises(ValueError):model_choice(x,("wait",))
    def test_budget(self):
        self.assertEqual(WIDTH*(2+CAP*4),1040)
if __name__=="__main__":unittest.main()
