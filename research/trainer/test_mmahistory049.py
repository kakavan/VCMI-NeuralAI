import unittest
from mmahistory049_patch import patch,ANCHOR
class Tests(unittest.TestCase):
    def test_patch(self):
        s=patch(ANCHOR)
        self.assertIn('calls == 5',s)
        self.assertIn('calls == 16',s)
        self.assertIn('COMMITTED 34 TO 9',s)
        self.assertLess(s.index('state->attackLogs.swap(restored)'),s.index(ANCHOR))
        self.assertIn('roundcounter=history->round',s)
        with self.assertRaises(ValueError):patch(s)
    def test_anchor(self):
        for s in ('',ANCHOR+ANCHOR):
            with self.assertRaises(ValueError):patch(s)
if __name__=='__main__':unittest.main()
