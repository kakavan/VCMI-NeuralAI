import unittest
from commit049_patch import patch_client,patch_server,SOURCE,RETURN,FLOW,CLIENT
from commit049 import expected_prefix, DEFEND, REFERENCE, descriptor
from preview049_patch import patch_client as preview,CLIENT as REPLAY

class Tests(unittest.TestCase):
    def test_server(self):
        src=SOURCE+'\n'+RETURN+'\n'+FLOW
        out=patch_server(src)
        self.assertIn('sequence049 == 3 ? 1',out)
        self.assertIn('verify("committed"',out)
        self.assertLess(out.index('recordAction049 = true'),out.index(FLOW))
        self.assertGreater(out.index('writeBlob("next-battle.bin"'),out.index(FLOW))
        with self.assertRaises(ValueError):patch_server(out)
    def test_client(self):
        src=preview('#include "CPlayerInterface.h"\n'+REPLAY)
        out=patch_client(src)
        self.assertLess(out.index('render(1)'),out.index('COMMIT 1 DEFEND'))
        self.assertLess(out.index('cb->battleMakeUnitAction(battleID, BattleAction::makeDefend(historical))'),out.index('refresh(current, "returned")'))
        with self.assertRaises(ValueError):patch_client(out)
    def test_prefix(self):
        lines=["PROMPT 6","ACTION {BattleAction: side '0', stackNumber '6', actionType '6', actionSubtype '-1', target {}} valid=1 | x","ACTION {BattleAction: side '1', stackNumber '13', actionType '8', actionSubtype '-1', target {19,35,}} valid=1 | x","PROMPT 2"]+['ACTION x']*70
        rows=expected_prefix(('\n'.join(lines)+'\n').encode())
        self.assertEqual(rows[-1],DEFEND+' | x')
        self.assertEqual(len(rows),5)
        with self.assertRaises(ValueError):expected_prefix(b'')
    def test_reference(self):
        self.assertEqual(len(REFERENCE),6)
        self.assertEqual(REFERENCE['post-units.bin'],REFERENCE['next-units.bin'])
        self.assertEqual(descriptor(b'x')[0],1)
if __name__=='__main__':unittest.main()
