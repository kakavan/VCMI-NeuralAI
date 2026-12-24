import unittest
from free049 import logical_log,check_ai,DEFEND
from free049_patch import patch_client,patch_server,TERMINAL

class Tests(unittest.TestCase):
    def test_log(self):
        raw=('STACK test\nHUMAN blue\nPROMPT 6\nACTION cancelled\nHIT cancelled\nACTION cancelled\nPROMPT 2\n'+DEFEND+' | test\nPROMPT 2\nACTION new\n').encode()
        out=logical_log(raw).decode()
        self.assertEqual(out,'STACK test\nHUMAN blue\nPROMPT 6\n'+DEFEND+' | test\nPROMPT 2\nACTION new\n')
        with self.assertRaises(ValueError):logical_log(raw+b'AUTO\n')
    def test_ai(self):
        rows=[dict(side=0,actor=6,step=1,type=1),dict(side=1,actor=13,step=2,type=3)]
        rec=[dict(branch_step=2,actor='1:6',type=3)]
        self.assertEqual(check_ai(rows,rec,True),1)
        with self.assertRaises(ValueError):check_ai(rows,[dict(branch_step=2,actor='1:6',type=4)],True)
    def test_client(self):
        src='if(stack->unitId() != 2 || stack->unitSide() != BattleSide::ATTACKER || std::filesystem::exists(base / "human-handoff.txt"))'
        out=patch_client(src)
        self.assertIn('battleInt->stackActivated(stack)',out)
        self.assertLess(out.index('VCMI_FREE049_DIR'),out.index(src))
    def test_server(self):
        src='recordAction049 = sequence049 == 1 || sequence049 == 17 || sequence049 == 32 || sequence049 == 33;\nif(sequence049 == 1 || sequence049 == 17 || sequence049 == 32 || sequence049 == 33 || sequence049 == 72)\n'+('(checkpoint049.filename() == "4" || checkpoint049.filename() == "5")\n'*2)
        anchor='\tresultProcessor->setBattleResult(battle, resultType, victoriusSide);'
        out=patch_server(src+anchor)
        self.assertEqual(out.count('VCMI_FREE049_DIR'),5)
        self.assertLess(out.index('castle-terminal.txt'),out.index(anchor))
        self.assertIn('out.close();',TERMINAL)
        with self.assertRaises(ValueError):patch_server(out)
if __name__=='__main__':unittest.main()
