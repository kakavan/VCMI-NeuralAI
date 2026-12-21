import gzip
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from opening_policy027 import choose

spec=importlib.util.spec_from_file_location("pilot027c",Path(__file__).with_name("027C1-random-pilot.py"))
pilot=importlib.util.module_from_spec(spec)
spec.loader.exec_module(pilot)

class Tests(unittest.TestCase):
    def test_plan(self):
        self.assertEqual(pilot.TOTAL,len(pilot.CONTROL_SEEDS)+len(pilot.TARGETS)*len(pilot.OPPONENTS)*len(pilot.SEEDS)*len(pilot.POLICIES))
        self.assertEqual(pilot.MAPS,("gym/ml-mini.vmap",))
        self.assertEqual(pilot.TARGETS,(30000,100000))
    def test_action_policy(self):
        for seed in pilot.SEEDS:
            for step in range(1,20):
                k={0:0,1:1,2:2,3:3,4:4}
                for p in pilot.POLICIES:
                    x=choose(list(k),k,p,seed,step)
                    self.assertIn(x,k)
                    self.assertEqual(x,choose(list(reversed(k)),k,p,seed,step))
                    if p=="attack_first": self.assertIn(x,(3,4))
    def test_policy_fallback(self):
        k={1:0,2:2}
        self.assertEqual(choose(list(k),k,"uniform",1,1),choose(list(k),k,"attack_first",1,1))
        with self.assertRaises(ValueError): choose([],{},"uniform",1,1)
    def test_frames(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)
            obj={"nodes":{k:[] for k in ("Global","Player","Unit","Hex","Action")},"active_action_ids":[0]}
            obj["nodes"]["Action"]=[[1]]
            data=json.dumps(obj).encode()
            h=hashlib.sha256(data).hexdigest()
            rows=[{"event":"start"},{"sha256":h},{"legal_ids":[0]},{"sha256":h},{"event":"result"}]
            f=path/"observations.jsonl.gz"
            with gzip.open(f,"wb") as w: w.write(data+b"\n"+data+b"\n")
            self.assertEqual(pilot.inspect_frames(path,rows),2)
            with gzip.open(f,"wb") as w: w.write(data+b"\n")
            with self.assertRaises(RuntimeError): pilot.inspect_frames(path,rows)
    def test_pair_gate(self):
        a=dict(seed=pilot.SEEDS[0],policy="uniform",status="PASS",initial="x",initial_own_value=500,initial_enemy_value=500,completion="terminal",enemy_loss_pct=10,own_loss_pct=80,win=False)
        b=dict(a,policy="attack_first",enemy_loss_pct=30)
        pair=pilot.compare_pairs([a,b])[0]
        self.assertEqual(pair["enemy_diff_pct"],20)
        with self.assertRaises(RuntimeError): pilot.compare_pairs([a,dict(b,initial="y")])
        self.assertIsNone(pilot.compare_pairs([a,dict(b,completion="engine_truncated",enemy_loss_pct=None,own_loss_pct=None,win=None)])[0]["enemy_diff_pct"])

if __name__=="__main__":
    unittest.main()
