import tempfile
import unittest
from pathlib import Path
from client049_patch import patch,ANCHOR
from client049 import audit

class Tests(unittest.TestCase):
    def test_patch(self):
        src=patch(ANCHOR)
        self.assertLess(src.index('VCMI_CLIENT049_PROOF'),src.index(ANCHOR))
        self.assertNotIn('battleMakeUnitAction',src)
    def test_anchor(self):
        for src in ('',ANCHOR*2,patch(ANCHOR)):
            with self.assertRaises(ValueError):patch(src)
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder=Path(self.temp.name)
        (self.folder/'1').mkdir()
        (self.folder/'1'/'units.txt').write_text('0 0 10 1 10 100\n1 1 0 2 0 0\n')
        self.rows=[dict(step=1,round=1,active=0,action="side '0'",units_observed=2),dict(step=2,action="side '1'")]
        self.line='1 0 | 1 1 0 2 0 0 | 0 0 10 1 10 100\n'
    def test_match(self):
        self.assertEqual(audit(self.line,self.folder,self.rows)[0]['units'],2)
    def test_mismatch(self):
        for line in ('',self.line*2,self.line.replace('1 0 |','2 0 |'),self.line.replace('10 100','9 99'),self.line.replace('0 0 10 1','0 0 10 2'),self.line.replace('1 1 0 2 0 0','0 1 0 2 0 0')):
            with self.assertRaises(ValueError):audit(line,self.folder,self.rows)
if __name__=='__main__':unittest.main()
