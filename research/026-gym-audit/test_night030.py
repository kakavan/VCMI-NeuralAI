import unittest
from night_policy030 import MODES,allowed_modes,choose_mode,select_root
from tempo030 import summary

def d(step,kinds):
    return {"step":step,"legal_ids":list(range(len(kinds))),"action_types":{str(i):k for i,k in enumerate(kinds)}}
def trace(*ds):
    return [{},{}]+[x for decision in ds for x in (decision,{})]+[{}]

class Tests(unittest.TestCase):
    def test_coverage(self):
        c={m:{"batches":0} for m in MODES}
        self.assertEqual(choose_mode(c,None),"shoot")
        for m in MODES:
            self.assertIn(m,allowed_modes(c));c[m]["batches"]+=1
        self.assertEqual(allowed_modes(c),MODES)
    def test_shoot(self):
        r=trace(d(1,[0,2]),d(2,[0,4]),d(3,[0,3]))
        self.assertEqual(select_root(r,"shoot",1,None)["step"],2)
    def test_early_late(self):
        r=trace(d(2,[0,2]),d(9,[0,3]),d(11,[0,4]))
        self.assertEqual(select_root(r,"early",1,None)["step"],2)
        self.assertEqual(select_root(r,"late",1,None)["step"],11)
    def test_cap(self):
        self.assertIsNone(select_root(trace(d(1,[4]*65)),"shoot",1,None))
        self.assertIsNotNone(select_root(trace(d(1,[4]*64)),"shoot",1,None))
    def test_tempo(self):
        s=[{"step":i,"round":i//2,"value":v,"damage_received":w} for i,(v,w) in enumerate([([100,200],[0,0]),([90,160],[10,40]),([95,150],[0,10]),([80,100],[15,50])])]
        x=summary(s,2)
        self.assertEqual(x["battle"]["first_observed_damage"]["side_receiving"],"both")
        self.assertEqual(x["battle"]["checkpoints"]["1"]["loss_pct_initial"],[10,20])
        self.assertEqual(x["from_root"]["checkpoints"]["1"]["loss_pct_initial"],[-5,5])
        self.assertEqual(x["final_net_loss_pct"],[20,50])
        self.assertNotIn("5",x["battle"]["checkpoints"])
    def test_no_damage(self):
        s=[{"step":0,"round":0,"value":[10,10],"damage_received":[0,0]},{"step":1,"round":0,"value":[10,10],"damage_received":[0,0]}]
        self.assertIsNone(summary(s)["battle"]["first_observed_damage"])
if __name__=="__main__":unittest.main()
