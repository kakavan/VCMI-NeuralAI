import json
from pathlib import Path
import tempfile
import unittest
from night031_edge_audit import REL, canonical
from canonical031 import normalize, Frames, verify_stream, digest

def obs(src,dst,attrs):
    return {"nodes":{"Unit":[1,2],"Action":[3,4]},"active_action_ids":[0,1],"edges":{REL:{"index":[src,dst],"attrs":attrs},"other":{"index":[[0,1],[1,0]],"attrs":[[],[]]}}}
def encoded(x):return canonical(x).encode()
class Tests(unittest.TestCase):
    def setUp(self):
        self.a=obs([0,1],[0,1],[[1,0],[0,1]])
        self.b=obs([1,0],[1,0],[[0,1],[1,0]])
    def test_equal_permutation(self):
        self.assertEqual(normalize(encoded(self.a)),normalize(encoded(self.b)))
        self.assertEqual(normalize(normalize(encoded(self.b))),normalize(encoded(self.b)))
    def test_wrong_association(self):
        self.b["edges"][REL]["attrs"].reverse()
        self.assertNotEqual(normalize(encoded(self.a)),normalize(encoded(self.b)))
    def test_other_relation(self):
        self.b["edges"]["other"]["index"][0].reverse()
        self.assertNotEqual(normalize(encoded(self.a)),normalize(encoded(self.b)))
    def test_legal_order(self):
        self.b["active_action_ids"].reverse()
        self.assertNotEqual(normalize(encoded(self.a)),normalize(encoded(self.b)))
    def test_multiplicity(self):
        a=obs([0,0,1],[0,0,0],[[1,0]]*3)
        b=obs([0,1,1],[0,0,0],[[1,0]]*3)
        self.assertNotEqual(normalize(encoded(a)),normalize(encoded(b)))
    def test_bad_endpoint(self):
        self.a["edges"][REL]["index"][0][0]=2
        with self.assertRaises(ValueError):normalize(encoded(self.a))
    def test_evidence(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);f=Frames(p)
            h=digest(f.capture(encoded(self.b)));f.close()
            (p/"trace.jsonl").write_text('{"event":"start"}\n'+json.dumps({"event":"initial","sha256":h})+"\n")
            self.assertEqual(verify_stream(p),{"frames":1,"reordered_frames":1})
            (p/"frame-hashes.jsonl").write_text("{}\n")
            with self.assertRaises(ValueError):verify_stream(p)
if __name__=="__main__":unittest.main()
