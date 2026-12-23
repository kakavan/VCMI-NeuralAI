import tempfile
import unittest
from pathlib import Path
from recorder049 import route,inventory,GETTER,DECL
SRC='#include "StdInc.h"\nvoid f(){auto x='+GETTER+'; auto y='+GETTER+';}\n'
class RecorderTests(unittest.TestCase):
    def test_route_all(self):
        s=route(SRC)
        self.assertEqual(s.count('checkpoint049TrainingLog()'),3)
        self.assertIn(DECL,s)
        self.assertNotIn(GETTER,s)
    def test_reject_unknown(self):
        with self.assertRaises(ValueError):route(SRC+'// VCMI_TRAIN_LOG')
    def test_reject_anchor(self):
        with self.assertRaises(ValueError):route(GETTER)
    def test_inventory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);p=root/'server/battles/BattleActionProcessor.cpp'
            p.parent.mkdir(parents=True);p.write_text(SRC)
            q=root/'lib/x.cpp';q.parent.mkdir();q.write_text(SRC)
            self.assertEqual(inventory(root),['server/battles/BattleActionProcessor.cpp','lib/x.cpp'])
            (root/'lib/bad.h').write_text(SRC)
            with self.assertRaises(ValueError):inventory(root)
if __name__=='__main__':unittest.main()
