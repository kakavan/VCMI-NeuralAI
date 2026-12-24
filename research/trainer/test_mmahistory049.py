import unittest
from mmahistory049_patch import patch,ANCHOR,NORMAL
class Tests(unittest.TestCase):
    def test_patch(self):
        s=patch(ANCHOR)
        self.assertIn('calls == 5',s)
        self.assertIn('calls == 16',s)
        self.assertIn('COMMITTED 34 TO 9',s)
        self.assertLess(s.index('state->attackLogs.swap(restored)'),s.index('state->onActiveStack(astack, roundcounter);'))
        self.assertLess(s.index('if(CastleNative::enabled())'),s.index('state->attackLogs.swap(restored)'))
        self.assertIn('roundcounter=history->round',s)
        with self.assertRaises(ValueError):patch(s)
    def test_anchor(self):
        for s in ('',NORMAL,ANCHOR+ANCHOR):
            with self.assertRaises(ValueError):patch(s)
    def test_native_and_normal(self):
        source=ANCHOR+'\n\t\treturn;\n\t}\n'+NORMAL
        out=patch(source)
        self.assertTrue(out.endswith(NORMAL))
        self.assertEqual(out.count('state->onActiveStack(astack, roundcounter);'),2)
        self.assertEqual(out.count('MMAI_HISTORY049_MATCH'),1)
        self.assertLess(out.index('MMAI_HISTORY049_MATCH'),out.index('state->onActiveStack'))
if __name__=='__main__':unittest.main()
