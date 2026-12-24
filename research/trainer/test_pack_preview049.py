import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest

class Tests(unittest.TestCase):
    def test_compact_success_and_failure(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)
            for d in ('logs','archives','castle-preview049/run','castle-client049/run','castle-checkpoint049/run','castle-replay042/run'):
                (root/d).mkdir(parents=True)
            log=root/'logs/test.log'
            preview=root/'castle-preview049/run'
            control=root/'castle-checkpoint049/run'
            (preview/'report.json').write_text('{}')
            (preview/'rewound-visual.txt').write_text('visual')
            (preview/'ignored.png').write_bytes(b'png')
            (preview/'ignored.bin').write_bytes(b'bin')
            (control/'report.json').write_text('{}')
            (control/'diagnostic.txt').write_text('diagnostic')
            log.write_text(f'PREVIEW049_SESSION {preview}\nCHECKPOINT049_SUMMARY {control}/report.json CHAIN049_PASS\n')
            for rc in (0,1):
                out=root/f'archives/result-{rc}.tar.gz'
                result=subprocess.run([sys.executable,str(Path(__file__).with_name('pack_preview049.py')),str(root),str(log),str(out),'--exit-code',str(rc)],capture_output=True,text=True,check=True)
                self.assertIn('SEND THIS FILE:',result.stdout)
                with tarfile.open(out) as a:
                    names=set(a.getnames())
                    self.assertIn('castle-preview049/run/rewound-visual.txt',names)
                    self.assertNotIn('castle-preview049/run/ignored.png',names)
                    self.assertNotIn('castle-preview049/run/ignored.bin',names)
                    self.assertEqual('castle-checkpoint049/run/diagnostic.txt' in names,bool(rc))
                    manifest=json.load(a.extractfile('manifest.json'))
                    self.assertEqual(manifest['exit_code'],rc)
                    for item in manifest['files']:
                        self.assertEqual(hashlib.sha256(a.extractfile(item['path']).read()).hexdigest(),item['sha256'])
if __name__=='__main__':unittest.main()
