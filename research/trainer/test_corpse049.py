import tempfile
from pathlib import Path
import unittest
from corpse049 import audit
from corpse049_patch import patch_client,patch_stacks
from preview049_patch import patch_client as pc, patch_stacks as ps, CLIENT
class Tests(unittest.TestCase):
    def test_patch(self):
        src=pc('#include "CPlayerInterface.h"\n'+CLIENT)
        out=patch_client(src)
        self.assertIn('++prompt >= 5 && prompt <= 6',out)
        self.assertIn('CLIENT_CORPSE_MATCH 9 11',out)
        with self.assertRaises(ValueError):patch_client(out)
        s=patch_stacks(ps('#include "StdInc.h"'))
        self.assertIn('anim->setType(ECreatureAnimType::HOLDING)',s)
        self.assertIn('anim->setType(ECreatureAnimType::DEAD)',s)
        self.assertIn('stackNeedsAmountBox(unit)',s)
        with self.assertRaises(ValueError):patch_stacks(s)
    def test_audit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);snap=root/'snap';out=root/'out';out.mkdir()
            for step in (9,11):
                s=snap/str(step);s.mkdir(parents=True)
                actor=1 if step==9 else 3
                (s/'before.txt').write_text(f'1 {actor}\n')
                (s/'units.txt').write_text(''.join(f'{u} {u//7} {0 if step==11 and u==1 else 10} {u} {0 if step==11 and u==1 else 10} {0 if step==11 and u==1 else 100}\n' for u in range(14)))
            for label,step in [('source',9),('rewound',9),('current',11),('returned',11)]:
                (out/(label+'-units.txt')).write_bytes((snap/str(step)/'units.txt').read_bytes())
                (out/(label+'-active.txt')).write_text(f'{1 if step==9 else 3}\n')
                (out/(label+'-visual.txt')).write_text(''.join(f'{u} {u} {u} 20 {0 if step==11 and u==1 else 10} {0 if step==11 and u==1 else 100} 1 {int(step==11 and u==1)} {int(not(step==11 and u==1))}\n' for u in range(14)))
            (out/'receipt.txt').write_text('CLIENT_CORPSE_MATCH 9 11\n')
            (out/'done').write_text('2\n')
            (out/'rewound-render.txt').write_text('RENDERED 1\n')
            (out/'returned-render.txt').write_text('RENDERED 2\n')
            groups,_=audit(out,snap);self.assertEqual(groups['rewound']['visual'][1][3],10)
            f=out/'returned-visual.txt';f.write_text(f.read_text().replace('1 1 1 20 0 0 1 1 0','1 1 1 20 0 0 1 0 1'))
            with self.assertRaises(ValueError):audit(out,snap)
if __name__=='__main__':unittest.main()
