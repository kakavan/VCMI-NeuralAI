import unittest
from event049_patch import patch_client,patch_dispatch,patch_battle,patch_lifecycle
from interactive049_patch import DISPATCH,BLOCKED
from preview049_patch import patch_client as pc,CLIENT
from corpse049_patch import patch_client as cc
from viewround049_patch import patch_client as vc
class Tests(unittest.TestCase):
    def test_nonblocking_turn(self):
        out=patch_client(vc(cc(pc('#include "CPlayerInterface.h"\n'+CLIENT))))
        for unwanted in ('wheel-phase.txt','sleep_for','unlockInterface','auto render =','input timeout','blockUI(true)','for(;;)'):
            self.assertNotIn(unwanted,out)
        self.assertIn('wheelEvent049=[=]',out)
        self.assertIn('commitEvent049=[=]',out)
        self.assertIn('auto capture = [live]()',out)
        self.assertIn('auto verify = [capture]',out)
        self.assertIn('auto write = [base]',out)
        self.assertLess(out.index('wheelEvent049=[=]'),out.index('commitEvent049=[=]'))
        self.assertLess(out.index('commitEvent049=[=]'),out.index('log("PLAY049 '))
        self.assertIn('R30.2 HUMAN CONTROL READY',out)
        self.assertIn('window->activateStack();',out)
    def test_input_only_wheel(self):
        other='\n'.join(x+'\n{\n}' for x in BLOCKED)
        s=patch_dispatch('#include "StdInc.h"\n'+other+'\n'+DISPATCH+'\n}\n')
        self.assertIn(other,s)
        self.assertIn('checkpoint049InteractiveWheel(distance.y<0?-1:1)',s)
        self.assertNotIn('interactiveInput049',s)
    def test_command_before_send(self):
        src='#include "BattleInterface.h"\n\tcommand.stackNumber = actor ? actor->unitId() : ((command.side == BattleSide::ATTACKER) ? -1 : -2);\n\tstacksController->setActiveStack(nullptr);\n\tcurInt->cb->battleMakeUnitAction(battleID, command);'
        s=patch_battle(src)
        self.assertLess(s.index('!checkpoint049InteractiveCommit(this,command,actor)'),s.index('stacksController->setActiveStack(nullptr)'))
    def test_end(self):
        self.assertIn('commitEvent049={};',patch_lifecycle('void CPlayerInterface::battleEnd(const BattleID & battleID, const BattleResult *br, QuestionID questionID)\n{'))
if __name__=='__main__':unittest.main()
