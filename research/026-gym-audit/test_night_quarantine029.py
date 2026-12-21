import json
from pathlib import Path
import tempfile
import unittest
from night_quarantine029 import checked_mismatch, systemic, EXIT_MISMATCH, LIFECYCLE

class Tests(unittest.TestCase):
    def test_isolation_threshold(self):
        self.assertFalse(systemic(1,1))
        self.assertFalse(systemic(2,8))
        self.assertTrue(systemic(2,4))
        self.assertTrue(systemic(3,8))
    def test_exact_diagnostic(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);b=p/"battle";b.mkdir()
            ref=[{"event":"start"},{"event":"initial"},{"event":"decision","step":1},
                 {"event":"transition","step":1,"sha256":"a"*64,"reward":2.0,"terminated":False,"truncated":False}]
            (p/"reference.jsonl").write_text("".join(json.dumps(x)+"\n" for x in ref))
            (b/"trace.jsonl").write_text("".join(json.dumps(x)+"\n" for x in ref[:3]))
            expected={k:ref[-1][k] for k in ("sha256","reward","terminated","truncated")}
            d={"schema":1,"category":"prefix_transition_mismatch","step":1,"branch_step":2,
               "expected":expected,"actual":dict(expected,sha256="b"*64)}
            (b/"prefix-mismatch.json").write_text(json.dumps(d))
            row={"returncode":EXIT_MISMATCH,**{k:False for k in LIFECYCLE}}
            self.assertEqual(checked_mismatch(row,b,p/"reference.jsonl",2),d)
            self.assertIsNone(checked_mismatch(dict(row,returncode=1),b,p/"reference.jsonl",2))
            self.assertIsNone(checked_mismatch(dict(row,timeout=True),b,p/"reference.jsonl",2))
            with self.assertRaises(ValueError):checked_mismatch(row,b,p/"reference.jsonl",1)
            d["actual"]=expected
            (b/"prefix-mismatch.json").write_text(json.dumps(d))
            with self.assertRaises(ValueError):checked_mismatch(row,b,p/"reference.jsonl",2)
    def test_missing_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            row={"returncode":EXIT_MISMATCH,**{k:False for k in LIFECYCLE}}
            with self.assertRaises(FileNotFoundError):checked_mismatch(row,Path(tmp),Path(tmp)/"ref",2)
if __name__=="__main__":unittest.main()
