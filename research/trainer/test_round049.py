import tempfile
from pathlib import Path
import unittest
from round049 import audit,PAIRS,ROUNDS
from bonus049_patch import patch_server,patch_library,ANCHOR,DECL
from checkpoint049_patch import LIB_CAPTURE
from round049_patch import patch_header,patch_library as round_patch,HEADER
from live049_patch import LIB as LIVE_LIB
from bonus049_patch import LIB as BONUS_LIB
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
    def test_round_patch(self):
        self.assertIn('round = value',patch_header(HEADER))
        s=patch_library(LIB_CAPTURE+'\n'+LIVE_LIB)
        out=round_patch(s)
        self.assertIn('apply(current,actor,currentRound)',out)
        self.assertIn('{{20,18},{36,34},{73,72},{73,1}}',out)
        self.assertIn('battle.getRound() != round',out)
        with self.assertRaises(ValueError):round_patch(out)
    def test_audit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);snap=root/'snap';out=root/'out'
            for i in {x for p in PAIRS for x in p}:
                s=snap/str(i);s.mkdir(parents=True)
                for k in ('battle','units','randomizer'):(s/(k+'.bin')).write_bytes(f'{i}-{k}'.encode())
            for cur,src in PAIRS:
                p=out/f'{cur}-{src}';p.mkdir(parents=True)
                rounds=ROUNDS[cur,src]
                (p/'stages.txt').write_text(f'decode_current\ndecode_target\nrounds {rounds[0]} {rounds[1]}\napply_target_bonuses\nrewound MATCH\nreturned MATCH\nchanged_bonus_nodes 1\nPASS\n')
                for tag,i in [('rewound',src),('returned',cur)]:
                    for k in ('battle','units','randomizer'):(p/f'{tag}-{k}.bin').write_bytes((snap/str(i)/(k+'.bin')).read_bytes())
            self.assertEqual(len(audit(out,snap)),4)
            (out/'20-18'/'rewound-units.bin').write_bytes(b'wrong')
            with self.assertRaises(ValueError):audit(out,snap)
if __name__=='__main__':unittest.main()
