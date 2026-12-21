import gzip
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from night_quarantine_r2_029 import checked_mismatch, EXIT_MISMATCH, LIFECYCLE

class Tests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        p=Path(self.temp.name)
        self.base=p/"baseline";self.base.mkdir()
        self.b=p/"battle";self.b.mkdir()
        self.ref=self.base/"trace.jsonl"
        self.row={"returncode":EXIT_MISMATCH,**{k:False for k in LIFECYCLE}}
        def frame(path,ids,marker):
            raw=json.dumps({"active_action_ids":ids,"nodes":{"Action":[[0],[1],[2]]},"marker":marker},sort_keys=True,separators=(",",":")).encode()
            with gzip.open(path/"observations.jsonl.gz","wb") as f:f.write(raw+b"\n")
            return hashlib.sha256(raw).hexdigest()
        x=frame(self.base,[0,1],"ref")
        y=frame(self.b,[0,2],"actual")
        start={"event":"start","seed":1}
        self.reference=[start,{"event":"initial","sha256":x},{"event":"decision","step":1,"sha256":x,"legal_ids":[0,1]}]
        self.actual=[start,{"event":"initial","sha256":y}]
        self.d={"schema":2,"category":"initial_state_mismatch","step":1,"branch_step":1,
                "expected":{"sha256":x,"legal_ids":[0,1]},"actual":{"sha256":y,"legal_ids":[0,2]}}
        self.write()
    def write(self):
        self.ref.write_text("".join(json.dumps(x)+"\n" for x in self.reference))
        (self.b/"trace.jsonl").write_text("".join(json.dumps(x)+"\n" for x in self.actual))
        (self.b/"prefix-mismatch.json").write_text(json.dumps(self.d))
    def check(self):return checked_mismatch(self.row,self.b,self.ref,1)
    def test_initial_divergence(self):
        self.assertEqual(self.check(),self.d)
    def test_same_hash_rejected(self):
        self.actual[1]["sha256"]=self.reference[1]["sha256"]
        self.d["actual"]["sha256"]=self.d["expected"]["sha256"]
        self.write()
        with self.assertRaises(ValueError):self.check()
    def test_forged_ids_rejected(self):
        self.d["actual"]["legal_ids"]=[1]
        self.write()
        with self.assertRaises(ValueError):self.check()
    def test_metadata_rejected(self):
        self.actual[0]={"event":"start","seed":2}
        self.write()
        with self.assertRaises(ValueError):self.check()
    def test_frame_tamper_rejected(self):
        with gzip.open(self.b/"observations.jsonl.gz","wb") as f:f.write(b"{}\n")
        with self.assertRaises(ValueError):self.check()
    def test_unknown_exit_fatal(self):
        self.assertIsNone(checked_mismatch(dict(self.row,returncode=1),self.b,self.ref,1))
        self.assertIsNone(checked_mismatch(dict(self.row,timeout=True),self.b,self.ref,1))
    def test_extra_frame_rejected(self):
        with gzip.open(self.b/"observations.jsonl.gz","ab") as f:f.write(b"{}\n")
        with self.assertRaises(ValueError):self.check()
if __name__=="__main__":unittest.main()
