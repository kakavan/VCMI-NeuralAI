import tempfile
from pathlib import Path
import unittest
from viewround049 import audit
from viewround049_patch import patch_client,patch_stacks,patch_library
from corpse049_patch import patch_client as cc,patch_stacks as cs
from preview049_patch import patch_client as pc, patch_stacks as ps, CLIENT
from live049_patch import LIB
class Tests(unittest.TestCase):
    def test_patch(self):
        out=patch_client(cc(pc('#include "CPlayerInterface.h"\n'+CLIENT)))
        self.assertIn('prompt == 19',out)
        self.assertIn('CLIENT_VIEWROUND_MATCH 9 34',out)
        self.assertIn('actual.bonuses != wanted.bonuses',out)
        self.assertIn('checkpoint049ApplyViewRound(*live',out)
        with self.assertRaises(ValueError):patch_client(out)
        s=patch_stacks(cs(ps('#include "StdInc.h"')))
        self.assertNotIn('(!unit->alive() && unit->unitId()!=1)',s)
        lib=patch_library(LIB)
        self.assertIn('reader.iser & list;',lib)
        self.assertIn('battle.checkpoint049ProbeSetRound(round)',lib)
    def test_audit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);snap=root/'snap';out=root/'out';out.mkdir()
            for step in (9,34):
                s=snap/str(step);s.mkdir(parents=True)
                actor=1 if step==9 else 6
                rnd=1 if step==9 else 3
                (s/'before.txt').write_text(f'{rnd} {actor}\n')
                (s/'units.txt').write_text(''.join(f'{u} {u//7} {0 if step==34 and u in (1,12) else 10} {u} {0 if step==34 and u in (1,12) else 10} {0 if step==34 and u in (1,12) else 100}\n' for u in range(14)))
            for label,step in [('source',9),('rewound',9),('current',34),('returned',34)]:
                (out/(label+'-units.txt')).write_bytes((snap/str(step)/'units.txt').read_bytes())
                (out/(label+'-active.txt')).write_text(f'{1 if step==9 else 6}\n')
                (out/(label+'-round.txt')).write_text(f'{1 if step==9 else 3}\n')
                (out/(label+'-state.txt')).write_text('BATTLE UNITS BONUSES DERIVED MATCH\n')
                (out/(label+'-visual.txt')).write_text(''.join(f'{u} {u} {u} 20 {0 if step==34 and u in (1,12) else 10} {0 if step==34 and u in (1,12) else 100} 1 {int(step==34 and u in (1,12))} {int(not(step==34 and u in (1,12)))}\n' for u in range(14)))
            (out/'receipt.txt').write_text('CLIENT_VIEWROUND_MATCH 9 34\n')
            (out/'done').write_text('2\n')
            (out/'rewound-render.txt').write_text('RENDERED 1\n')
            (out/'returned-render.txt').write_text('RENDERED 2\n')
            groups,_=audit(out,snap);self.assertEqual(groups['rewound']['round'],1)
            (out/'returned-round.txt').write_text('1\n')
            with self.assertRaises(ValueError):audit(out,snap)
if __name__=='__main__':unittest.main()
