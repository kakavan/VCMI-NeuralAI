import importlib.util
import unittest
from pathlib import Path

p=Path(__file__).with_name("028B-branch-pilot.py")
s=importlib.util.spec_from_file_location("pilot028b",p)
m=importlib.util.module_from_spec(s)
s.loader.exec_module(m)

class Tests(unittest.TestCase):
    def test_budget(self):
        self.assertEqual(m.TOTAL,331)
        self.assertEqual(sum(x["legal_count"] for x in m.STATES),82)
    def test_rank(self):
        spec=dict(id="X",target=30000,seed=1,step=1,hash="h",picks={"attack_first":1})
        ref=[{}, {}, {"legal_ids":[1,2],"action_types":{"1":3,"2":0},"chosen":1}]
        rows=[dict(action=a,continuation_seed=s,control=False,completion="terminal",status="PASS",enemy_loss_pct=10*a,own_loss_pct=50,win=False) for a in [1,2] for s in m.CONTINUATION]
        result=m.summarize(spec,ref,rows)
        self.assertEqual(result["best_action"],2)
        self.assertEqual(result["actions"][1]["mean_paired_enemy_diff_pct"],10)
        rows[-1]["completion"]="engine_truncated"
        self.assertIsNone(m.summarize(spec,ref,rows)["best_action"])
    def test_missing(self):
        spec=dict(id="X",target=30000,seed=1,step=1,hash="h",picks={})
        ref=[{}, {}, {"legal_ids":[1],"action_types":{"1":0},"chosen":1}]
        with self.assertRaises(RuntimeError):m.summarize(spec,ref,[])

if __name__=="__main__":
    unittest.main()
