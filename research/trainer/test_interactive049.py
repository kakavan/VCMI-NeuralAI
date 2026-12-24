import unittest
from interactive049_journal import branch
from interactive049_patch import patch_client,patch_engine,patch_dispatch,patch_ai,patch_server,DISPATCH,BLOCKED,DECL,ANCHOR,ACTION
from preview049_patch import patch_client as pc,CLIENT,ENGINE,patch_engine as pe
from corpse049_patch import patch_client as cc
from viewround049_patch import patch_client as vc
class Tests(unittest.TestCase):
    def test_journal(self):
        raw=b"PROMPT 6\nROOT049 1\nPLAY049 1 1 6\nACTION side '0', A\nACTION side '1', B\nPROMPT 2\nROOT049 2\nPLAY049 2 1 6\nACTION side '0', C\nACTION side '1', D\nPROMPT 3\nROOT049 3\nPLAY049 3 3 3\nACTION side '0', E\n"
        log,ids,plays,pending=branch(raw)
        self.assertEqual(ids,[2])
        self.assertNotIn(b" B\n",log);self.assertNotIn(b" A\n",log)
        self.assertIn(b"PROMPT 6\nACTION side '0', C",log)
        self.assertEqual(plays,[(1,1,6),(2,1,6),(3,3,3)])
        self.assertIsNone(pending)
        with self.assertRaises(ValueError):branch(raw+b'PROMPT 2\nROOT049 4\nPLAY049 4 2 2\n')
    def test_client(self):
        s=patch_client(vc(cc(pc('#include "CPlayerInterface.h"\n'+CLIENT))))
        self.assertIn('checkpoint049MMAIRoot(selected,true',s)
        self.assertIn('battleInt->stackActivated(actor);',s)
        self.assertNotIn('first.reset();',s)
        self.assertNotIn('cb->battleMakeUnitAction',s)
    def test_input(self):
        # Match the actual upstream ordering: keyboard and click handlers
        # precede dispatchMouseScrolled and the helper definition.
        s=patch_dispatch('#include "StdInc.h"\n'+'\n'.join(x+'\n{\n}' for x in BLOCKED)+'\n'+DISPATCH+'\n}\n')
        declaration=s.index('namespace { bool interactiveInput049(int direction); }')
        definition=s.index('bool interactiveInput049(int direction)\n{')
        for name in BLOCKED:
            self.assertLess(declaration,s.index(name))
            self.assertLess(s.index(name),definition)
        self.assertEqual(s.count('bool interactiveInput049(int direction)\n{'),1)
        self.assertIn('keyName=="Return"',s)
        self.assertIn('interactiveInput049(distance.y<0?-1:1)',s)
    def test_ai(self):
        s=patch_ai('using AT = S15::ActionType;\nstate = initState(battle.get());')
        self.assertIn('s.G=x.graph;',s)
        self.assertIn('interactiveOwner049=this;',s)
    def test_server(self):
        src=DECL+'\n'+ANCHOR+'\nrecordAction049 = sequence049 == 1 || sequence049 == 17 || sequence049 == 32 || sequence049 == 33;\nif(sequence049 == 1 || sequence049 == 17 || sequence049 == 32 || sequence049 == 33 || sequence049 == 72)\n'+ACTION+'\n\tresultProcessor->setBattleResult(battle, resultType, victoriusSide);'
        s=patch_server(src)
        self.assertLess(s.index('apply(target);verify(target)'),s.index(ACTION))
        self.assertIn('abandoned root selected',s)
        self.assertIn('050 rejected native action',s)
if __name__=='__main__':unittest.main()
