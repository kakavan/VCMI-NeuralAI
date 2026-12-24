import unittest
import checkpoint049_patch as C
from capture_search_patch import patch_server

class Tests(unittest.TestCase):
    def test_patch(self):
        src=C.FUNCTION+'\n'+C.ACTION+'\n}\n'
        s=patch_server(src)
        self.assertIn('if(sequence049==wanted)',s)
        self.assertLess(s.index('auto execute ='),s.index(C.ACTION))
        self.assertGreater(s.index('R1A_MATCH'),s.index(C.ACTION))
        self.assertNotIn('recordedActions049',s)
        self.assertNotIn('recordAction049',s)
        self.assertNotIn('VCMI_CHECKPOINT049_DIR',s)
        self.assertEqual(s.count(C.ACTION),1)
    def test_anchor(self):
        with self.assertRaises(ValueError):patch_server('')
if __name__=='__main__':unittest.main()
