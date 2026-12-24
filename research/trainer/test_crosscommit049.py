import unittest
from crosscommit049_patch import patch_server,patch_client,cross_server,DECL,ANCHOR,FLOW,CLIENT
from crosscommit049 import expected_prefix,EXPECTED_NEXT
class Tests(unittest.TestCase):
    def test_patch(self):
        src=DECL+'\n'+ANCHOR+'\nrecordAction049 = sequence049 == 1 || sequence049 == 17 || sequence049 == 32 || sequence049 == 33;\n'+FLOW
        out=patch_server(src)
        self.assertIn('recordedActions049.at(9)',out)
        self.assertIn('checkpoint049ApplyViewRound',out)
        self.assertLess(out.index('verify("committed"'),out.index(FLOW))
        self.assertIn('filename() == "34"',out)
        self.assertIn('makeMeleeAttack(historical',patch_client(CLIENT))
        with self.assertRaises(ValueError):patch_server(out)
    def test_prefix(self):
        rows=['ACTION '+str(i) for i in range(72)]
        rows[8]="ACTION stackNumber '1', actionType '8' target {35,19,}"
        rows[33]="ACTION stackNumber '6', actionType '8'"
        out=expected_prefix(('\n'.join(rows)+'\n').encode())
        self.assertEqual(len(out),34)
        self.assertEqual(out[-1],rows[8])
        self.assertEqual(len(EXPECTED_NEXT),3)
        with self.assertRaises(ValueError):expected_prefix(b'')
if __name__=='__main__':unittest.main()
