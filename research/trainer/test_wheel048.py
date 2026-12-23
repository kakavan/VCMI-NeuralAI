import unittest
from wheel048_patch import patch_wheel,ANCHOR
class WheelTests(unittest.TestCase):
    def test_patch(self):
        s=patch_wheel(ANCHOR+'}\n')
        self.assertIn('distance.y < 0',s)
        self.assertIn('VCMI_TRAINER048_WHEEL',s)
        self.assertIn('wheel-armed',s)
        self.assertIn('wheel-request',s)
        self.assertEqual(s.count(ANCHOR),1)
    def test_reject_duplicate(self):
        with self.assertRaises(ValueError):patch_wheel(ANCHOR+ANCHOR)
    def test_reject_repatch(self):
        with self.assertRaises(ValueError):patch_wheel(patch_wheel(ANCHOR+'}\n'))
if __name__=='__main__':unittest.main()
