import importlib.util
import unittest
from pathlib import Path
p=Path(__file__).with_name("028C-confirm-pilot.py")
s=importlib.util.spec_from_file_location("pilot028c",p)
m=importlib.util.module_from_spec(s)
s.loader.exec_module(m)

class Tests(unittest.TestCase):
    def setUp(self):
        self.spec=m.STATES[0]
        self.ids=list(m.SHORTLIST["S01"])
        self.ref=[{} for _ in range(2+2*(self.spec["step"]-1))]+[{"legal_ids":self.ids,"action_types":{str(a):3 for a in self.ids},"chosen":752}]
        self.rows=[dict(action=a,continuation_policy=p,continuation_seed=s,status="PASS",control=False,completion="terminal",enemy_loss_pct=80 if a==519 else 70,own_loss_pct=100,win=False) for a in self.ids for p in m.CONT_POLICIES for s in m.CONTINUATION]
    def test_budget(self):
        self.assertEqual(m.TOTAL,243)
        self.assertTrue(set(m.CONTINUATION).isdisjoint(range(88001,88005)))
    def test_pair(self):
        r=m.summarize(self.spec,self.ref,self.rows)
        self.assertEqual(r["candidate_action"],519)
        for group in r["continuations"]:
            a=next(x for x in group["actions"] if x["action"]==519)
            self.assertEqual(a["mean_enemy_diff_pct"],10)
            self.assertEqual(a["enemy_better"],8)
    def test_missing(self):
        with self.assertRaises(RuntimeError):m.summarize(self.spec,self.ref,self.rows[:-1])
    def test_truncation(self):
        self.rows[0].update(completion="engine_truncated",enemy_loss_pct=None,own_loss_pct=None,win=None)
        r=m.summarize(self.spec,self.ref,self.rows)
        a=r["continuations"][0]["actions"][0]
        self.assertFalse(a["complete"])
        self.assertIsNone(a["mean_enemy_diff_pct"])

if __name__=="__main__":
    unittest.main()
