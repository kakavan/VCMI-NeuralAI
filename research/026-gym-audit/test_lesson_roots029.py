import unittest
from lesson_roots029 import active_quantity, select_root, MAX_TOTAL

class Tests(unittest.TestCase):
    def test_marker(self):
        a="\x1b[31m\x1b[107m\x1b[7m    1\x1b[0m"
        self.assertEqual(active_quantity("             Qty |   40"+a+" |   50 |"),1)
        with self.assertRaises(ValueError):active_quantity("Qty | 1 | "+a+" |")
        with self.assertRaises(ValueError):active_quantity("Qty | 1 | 50 |")
    def test_select(self):
        d=lambda step,kind:dict(step=step,legal_ids=list(range(len(kind))),action_types={str(i):k for i,k in enumerate(kind)})
        ds=[d(1,[0,2]),d(2,[1,3]),d(3,[0,4]),d(4,[2]*33)]
        self.assertEqual(select_root(ds,[1,2,1,1])["step"],3)
        self.assertEqual(select_root(ds,[1,2,2,1])["step"],1)
        self.assertIsNone(select_root(ds,[2,2,2,1]))
        self.assertEqual(MAX_TOTAL,387)

if __name__=="__main__":
    unittest.main()
