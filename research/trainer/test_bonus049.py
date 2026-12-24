import tempfile
from pathlib import Path
import unittest
from bonus049 import audit,PAIRS
from bonus049_patch import patch_server,patch_library,ANCHOR,DECL
from checkpoint049_patch import LIB_CAPTURE
class Tests(unittest.TestCase):
    def test_patch(self):
        s=patch_server(DECL+'\n'+ANCHOR)
        self.assertIn('checkpoint049BonusProbe',s)
        with self.assertRaises(ValueError):patch_server(s)
        lib=patch_library(LIB_CAPTURE)
        self.assertIn('049 shadow derived stats mismatch',lib)
        self.assertIn('static std::vector<std::byte> checkpoint049TimelineShadow',lib)
        self.assertIn('copyBonuses049',lib)
        with self.assertRaises(ValueError):patch_library(lib)
    def test_audit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);snap=root/'snap';out=root/'out'
            for i in {x for p in PAIRS for x in p}:
                s=snap/str(i);s.mkdir(parents=True)
                for k in ('battle','units','randomizer'):(s/(k+'.bin')).write_bytes(f'{i}-{k}'.encode())
            for cur,src in PAIRS:
                p=out/f'{cur}-{src}';p.mkdir(parents=True)
                (p/'stages.txt').write_text('decode_current\ndecode_target\napply_target_bonuses\nrewound MATCH\nreturned MATCH\nchanged_bonus_nodes 1\nPASS\n')
                for tag,i in [('rewound',src),('returned',cur)]:
                    for k in ('battle','units','randomizer'):(p/f'{tag}-{k}.bin').write_bytes((snap/str(i)/(k+'.bin')).read_bytes())
            self.assertEqual(len(audit(out,snap)),3)
            (out/'5-1'/'rewound-units.bin').write_bytes(b'wrong')
            with self.assertRaises(ValueError):audit(out,snap)
if __name__=='__main__':unittest.main()
