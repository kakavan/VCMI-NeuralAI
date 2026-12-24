import unittest
from continue049_patch import patch_server,patch_client,ACTION,CLIENT
from commit049_patch import NEXT
from continue049 import REFERENCE

class Tests(unittest.TestCase):
    def test_patch(self):
        s=patch_server(ACTION+NEXT)
        self.assertLess(s.index('recordAction049 = true;'),s.index(ACTION))
        self.assertIn('checkpoint049.filename() == "5"',s)
        c=patch_client(CLIENT)
        self.assertIn('battleInt->stackActivated(stack)',c)
        self.assertIn('human-handoff.txt',c)
        self.assertLess(c.index('return; // Normal GUI'),c.index(CLIENT))
        self.assertNotIn('battleMakeUnitAction',c)
        with self.assertRaises(ValueError):patch_client(c)
    def test_reference_chain(self):
        self.assertEqual(len(REFERENCE[4]['blobs']),9)
        self.assertEqual(len(REFERENCE[5]['blobs']),9)
        for k in ('battle','units','randomizer'):
            self.assertEqual(REFERENCE[4]['blobs']['next-'+k+'.bin'],REFERENCE[5]['blobs']['before-'+k+'.bin'])
if __name__=='__main__':unittest.main()
