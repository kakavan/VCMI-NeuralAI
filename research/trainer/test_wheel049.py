import tempfile
from pathlib import Path
import unittest
from wheel049 import audit_wheel
from wheel049_patch import patch_client,patch_dispatch,DISPATCH,BLOCKED
from preview049_patch import patch_client as preview_patch,CLIENT

class Tests(unittest.TestCase):
    def test_patch_client(self):
        src=preview_patch('#include "CPlayerInterface.h"\n'+CLIENT)
        out=patch_client(src)
        self.assertLess(out.index('awaitWheel("down", -1)'),out.index('apply(*first)'))
        self.assertLess(out.index('render(1)'),out.index('awaitWheel("up", 1)'))
        self.assertLess(out.index('awaitWheel("up", 1)'),out.index('refresh(current, "returned")'))
        self.assertIn('wheel-phase.txt", "failed',out)
        with self.assertRaises(ValueError):patch_client(out)
    def test_patch_dispatch(self):
        src='#include "StdInc.h"\n'+DISPATCH+'\n}\n'+'\n'.join(x+'\n{\n}\n' for x in BLOCKED)
        out=patch_dispatch(src)
        self.assertIn('distance.y < 0',out)
        self.assertIn('distance.y > 0',out)
        self.assertEqual(out.count('std::getenv("VCMI_WHEEL049_TEST")'),len(BLOCKED)+1)
        with self.assertRaises(ValueError):patch_dispatch(out)
    def test_receipts(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            (p/'wheel-phase.txt').write_text('done\n')
            (p/'wheel-down.txt').write_text('-1\n')
            (p/'wheel-up.txt').write_text('1\n')
            self.assertEqual(audit_wheel(p),dict(back=-1,forward=1))
            (p/'wheel-up.txt').write_text('-1\n')
            with self.assertRaises(ValueError):audit_wheel(p)
if __name__=='__main__':unittest.main()
