import copy
import unittest
from lesson_maps029 import armies, patch_objects, expected_quantities, render_quantities, SPLITS

class Tests(unittest.TestCase):
    def test_equal_composition(self):
        for n in SPLITS:
            a=armies(n)
            self.assertEqual(len(a["red"]),7)
            self.assertEqual(sum(s["amount"] for s in a["red"] if s.get("type")=="core:pikeman"),60)
            self.assertEqual(sum(s["amount"] for s in a["red"] if s.get("type")=="core:marksman"),40)
            self.assertEqual(sum(bool(x) for x in a["red"]),2+n)
            self.assertEqual(a["blue"][0]["amount"],50)
    def test_patch_only_army(self):
        old={f"hero_{i}":{"type":"hero","options":{"owner":"red" if i%2==0 else "blue","type":f"ml:hero_{i}","army":[{}]*7,"name":str(i)}} for i in range(4)}
        old["town_0"]={"type":"town"}
        before=copy.deepcopy(old)
        new=patch_objects(old,3)
        self.assertEqual(old,before)
        self.assertEqual(new["hero_2"]["options"]["army"],armies(3)["red"])
        for i in range(4):new[f"hero_{i}"]["options"]["army"]=old[f"hero_{i}"]["options"]["army"]
        self.assertEqual(new,old)
    def test_renderer(self):
        q=expected_quantities(3)
        row=lambda v:"".join(f"{n if n else '':>5}" for n in v)
        text=f"{'Qty':>16} |{row(q[0])} |{row(q[1])} |"
        self.assertEqual(render_quantities(text),q)
        with self.assertRaises(ValueError):render_quantities("bad")
if __name__=="__main__":
    unittest.main()
