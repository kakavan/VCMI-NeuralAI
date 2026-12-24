import tempfile
from pathlib import Path
import unittest
from preview049 import audit
from preview049_patch import CLIENT,ENGINE,DECL,patch_client,patch_engine,patch_header,patch_stacks

class Tests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        base=Path(self.temp.name);self.snap=base/'snap';self.preview=base/'preview';self.preview.mkdir()
        for i in (1,3):
            s=self.snap/str(i);s.mkdir(parents=True)
            (s/'before.txt').write_text(f'1 {i}\n')
            (s/'units.txt').write_text(''.join(f'{u} {u//7} 10 {u+i} 10 100\n' for u in range(14)))
        for label,i in [('source',1),('rewound',1),('current',3),('returned',3)]:
            p=self.preview
            (p/(label+'-units.txt')).write_bytes((self.snap/str(i)/'units.txt').read_bytes())
            (p/(label+'-active.txt')).write_text(f'{i}\n')
            (p/(label+'-visual.txt')).write_text(''.join(f'{u} {u+i} {u+i} 20 10 100 1\n' for u in range(14)))
        (p/'receipt.txt').write_text('CLIENT_PREVIEW_MATCH 1 3\n')
        (p/'done').write_text('2\n')
        (p/'rewound-render.txt').write_text('RENDERED 1\n')
        (p/'returned-render.txt').write_text('RENDERED 2\n')
    def test_pass(self):
        groups,moved=audit(self.preview,self.snap);self.assertEqual(len(moved),14)
    def test_wrong_return(self):
        p=self.preview/'returned-visual.txt';p.write_text(p.read_text().replace('0 3 3 20','0 3 99 20'))
        with self.assertRaises(ValueError):audit(self.preview,self.snap)
    def test_render_missing(self):
        (self.preview/'done').write_text('1\n')
        with self.assertRaises(ValueError):audit(self.preview,self.snap)
    def test_wrong_health(self):
        p=self.preview/'rewound-visual.txt';p.write_text(p.read_text().replace('10 100 1','10 99 1'))
        with self.assertRaises(ValueError):audit(self.preview,self.snap)
    def test_patch(self):
        c=patch_client('#include "CPlayerInterface.h"\n'+CLIENT)
        self.assertIn('apply(*first)',c);self.assertIn('apply(current)',c)
        self.assertLess(c.index('render(2)'),c.index(CLIENT))
        self.assertNotIn('battleMakeUnitAction',c)
        self.assertIn('VCMI_PREVIEW049_DIR',patch_engine('#include "StdInc.h"\n'+ENGINE))
        self.assertIn('checkpoint049Refresh',patch_header(DECL))
        self.assertIn('anim->pos.x = coords.x',patch_stacks('#include "StdInc.h"'))
        with self.assertRaises(ValueError):patch_client(c)
if __name__=='__main__':unittest.main()
