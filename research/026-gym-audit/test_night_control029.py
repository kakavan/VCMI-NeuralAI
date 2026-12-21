import json
from pathlib import Path
import tempfile
import unittest
from night_control029 import verify_control

class Tests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.p=Path(t.name)
        self.ref=[{"event":"start"},{"event":"initial"},{"event":"decision","step":1,"chosen":7},{"event":"transition","step":1,"reward":1},{"event":"result","status":"terminal","wall_seconds":1}]
        self.rows=[dict(x) for x in self.ref];self.rows[3]["reward"]=2
        self.spec={"step":1,"seed":9,"target":30000,"fingerprint":"ref"}
        self.write();self.calls=0
    def write(self):
        (self.p/"trace.jsonl").write_text("".join(json.dumps(x)+"\n" for x in self.rows))
    def verify(self,path,spec,*args):
        self.calls+=1
        if spec["fingerprint"]!="actual":raise RuntimeError("full baseline control changed")
        return {"fingerprint":"actual","completion":"terminal"}
    def validate(self,*args):return {"fingerprint":"actual"}
    def run_check(self,control=True,verify=None,validate=None):
        return verify_control(verify or self.verify,validate or self.validate,self.p,self.spec,self.ref,7,9,"attack_first",control)
    def test_quarantine(self):
        result,diag=self.run_check();self.assertIsNone(result);self.assertEqual(diag["category"],"full_control_mismatch");self.assertEqual(diag["first_row"],3);self.assertEqual(self.calls,2)
    def test_valid(self):
        self.assertEqual(self.run_check(verify=lambda *a:{"ok":True}),({"ok":True},None))
    def test_unknown_error(self):
        def fail(*a):raise RuntimeError("frame hash")
        with self.assertRaisesRegex(RuntimeError,"frame hash"):self.run_check(verify=fail)
    def test_noncontrol(self):
        with self.assertRaisesRegex(RuntimeError,"full baseline"):self.run_check(False)
    def test_invalid_full_trace(self):
        def fail(*a):raise RuntimeError("observation hash mismatch")
        with self.assertRaisesRegex(RuntimeError,"observation hash mismatch"):self.run_check(validate=fail)
    def test_same_fingerprint(self):
        with self.assertRaisesRegex(ValueError,"no full-control"):self.run_check(validate=lambda *a:{"fingerprint":"ref"})
    def test_prefix(self):
        self.rows[2]["chosen"]=8;self.write()
        with self.assertRaisesRegex(ValueError,"prefix"):self.run_check()
    def test_no_semantic_difference(self):
        self.rows=[dict(x) for x in self.ref];self.rows[-1]["wall_seconds"]=2;self.write()
        with self.assertRaisesRegex(ValueError,"unverified"):self.run_check()
if __name__=="__main__":unittest.main()
