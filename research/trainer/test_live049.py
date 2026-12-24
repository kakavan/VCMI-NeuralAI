import tempfile
from pathlib import Path
import unittest
from live049_patch import ANCHOR,patch_server,patch_library
from live049 import audit,RECEIPT,KINDS

class Tests(unittest.TestCase):
    def test_patch(self):
        src='DLL_LINKAGE std::string checkpoint049DerivedProof(const BattleInfo & battle);\n'+ANCHOR
        result=patch_server(src)
        self.assertIn('live->activeStack = currentActive;',result)
        self.assertIn('verify("returned"',result)
        self.assertIn('verify("recovered"',result)
        self.assertNotIn('sendPack(',result)
        self.assertIn('checkpoint049LoadLiveUnits',patch_library('checkpoint049SerializeUnits'))
        for fn,s in ((patch_server,result),(patch_library,patch_library('checkpoint049SerializeUnits'))):
            with self.assertRaises(ValueError):fn(s)
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        base=Path(self.temp.name);self.snap=base/'snap';self.live=base/'live'
        for i in (1,2,3):
            s=self.snap/str(i);s.mkdir(parents=True)
            p=self.live/str(i);p.mkdir(parents=True)
            (p/'world.bin').write_bytes(b'world')
            for kind in KINDS:(s/(kind+'.bin')).write_bytes(f'{kind}{i}'.encode())
            if i>1:
                (p/'receipt.txt').write_text(f'LIVE_MATCH {i-1} {i}\n')
                for prefix,ref in [('rewound',i-1),('returned',i)]:
                    (p/(prefix+'.txt')).write_text(RECEIPT)
                    for kind in KINDS:(p/f'{prefix}-{kind}.bin').write_bytes(f'{kind}{ref}'.encode())
    def test_pass(self):
        self.assertEqual(len(audit(self.live,self.snap)),2)
    def test_wrong_rng(self):
        (self.live/'3'/'returned-randomizer.bin').write_bytes(b'bad')
        with self.assertRaises(ValueError):audit(self.live,self.snap)
    def test_world_changed(self):
        (self.live/'3'/'world.bin').write_bytes(b'bad')
        with self.assertRaises(ValueError):audit(self.live,self.snap)
if __name__=='__main__':unittest.main()
