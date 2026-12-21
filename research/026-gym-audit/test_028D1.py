import importlib.util
import unittest
from pathlib import Path
p=Path(__file__).with_name("028D1-dataset-pilot.py")
s=importlib.util.spec_from_file_location("pilot028d",p)
m=importlib.util.module_from_spec(s)
s.loader.exec_module(m)

class Tests(unittest.TestCase):
    def test_budget(self):
        self.assertEqual(m.MAX_TOTAL,2080)
        self.assertEqual(len({x["seed"] for x in m.CASES}),16)
        self.assertEqual(sum(x["split"]=="validation" for x in m.CASES),4)
    def test_selection(self):
        d=lambda n,k:dict(step=n,legal_ids=list(range(k)))
        rows=[{}, {},d(1,33),{},d(2,2),{},d(3,3),{},{}]
        self.assertEqual(m.select_position(rows,1)["step"],2)
        self.assertEqual(m.select_position(rows,3)["step"],3)
        self.assertIsNone(m.select_position([{}, {},d(1,33),{},{}],1))
    def test_labels(self):
        spec=dict(id="X",split="development",target=30000,seed=1,initial="i",fingerprint="f")
        d=dict(step=1,sha256="h",chosen=1,legal_ids=[1,2],action_types={"1":0,"2":3})
        rows=[dict(action=a,continuation_policy=p,continuation_seed=s,status="PASS",control=False,completion="terminal",enemy_loss_pct=80,own_loss_pct=20,win=True,fingerprint="x") for a in d["legal_ids"] for p in m.CONT_POLICIES for s in m.CONTINUATION]
        result=m.make_labels(spec,d,rows)
        self.assertTrue(result["complete"])
        self.assertEqual(m.compact_state(result)["terminal_rollouts"],8)
        rows[-1].update(completion="engine_truncated",enemy_loss_pct=None,own_loss_pct=None,win=None)
        self.assertFalse(m.make_labels(spec,d,rows)["complete"])
        with self.assertRaises(RuntimeError):m.make_labels(spec,d,rows[:-1])

    def test_failure_report(self):
        rows=[{"status":"PASS"},{"status":"failed","id":"D08","seed":274008,"returncode":1,"error_category":"worker_exit","error":"private path","batch":"baselines"}]
        r=m.failure_summary(rows)
        self.assertEqual((r["attempted"],r["passed"],r["failed"]),(2,1,1))
        self.assertEqual(r["failures"][0]["seed"],274008)
        self.assertNotIn("error",r["failures"][0])
        self.assertEqual(m.error_category({"returncode":1},RuntimeError("worker failure"),"ValueError: unexpected HP gain"),"signed_hp_rejected")
        self.assertEqual(m.error_category({"timeout":True},RuntimeError("worker failure")),"worker_timeout")

if __name__=="__main__":
    unittest.main()
