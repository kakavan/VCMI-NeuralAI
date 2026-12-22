import unittest
import torch
from targets034 import interval_losses,role_values,make_targets
from run_team034 import Expert,aux_loss,eval_predictions
from action_features033 import WIDTH

class Tests(unittest.TestCase):
    def test_intervals(self):
        s={"checkpoints":{"1":{"step":4,"loss_pct_initial":[5,10]},"3":{"step":6,"loss_pct_initial":[15,30]}},
           "last_observation_by_round":{"1":{"step":4,"loss_pct_initial":[5,10]},"2":{"step":6,"loss_pct_initial":[15,30]}}}
        w=interval_losses(s,4,6)
        self.assertEqual(w[1],(.05,.1))
        self.assertEqual(w[3],w[5])
        self.assertEqual(role_values(2,w)["MOVE"],([.3,.15],True))
        self.assertFalse(role_values(2,w)["ATTACK"][1])
        self.assertAlmostEqual(role_values(2,w)["TEAM"][0][0],.2)
        with self.assertRaises(ValueError):interval_losses(s,4,7)
    def test_join(self):
        policies=("a","b")
        lab={"step":1,"labels":[{"action":7,"type":3,"by_policy":{p:{"outcomes":[{"seed":i,"trace_fingerprint":p+str(i),"own_loss_pct":4,"enemy_loss_pct":8} for i in (1,2)]} for p in policies}}]}
        alternatives=[];steps={}
        for p in policies:
            for i in (1,2):
                z={"step":1,"loss_pct_initial":[4,8]}
                alternatives.append({"action":7,"policy":p,"seed":i,"fingerprint":p+str(i),"root_action":{"next_action_type":3},
                   "terminal_net_loss_pct":[4,8],"summary":{"checkpoints":{"1":z},"last_observation_by_round":{"0":z}}})
                steps[f"a7-{p}-s{i}"]=1
        r={"label":lab,"tempo":{"alternatives":alternatives},"branch_steps":steps}
        result=make_targets(r,policies)
        self.assertEqual(result["ATTACK"],{"y":[[.08,.04]],"mask":[True]})
        self.assertEqual(result["MOVE"]["mask"],[False])
        r["tempo"]["alternatives"].pop()
        with self.assertRaises(ValueError):make_targets(r,policies)
    def test_model_and_mask(self):
        ns={"Unit":1,"Action":1};es={str(("Unit","Has","Action")):0}
        x=({"Unit":torch.ones(2,1),"Action":torch.ones(3,1)},
           {next(iter(es)):(torch.tensor([[0,1],[0,1]]),torch.empty(2,0))},torch.tensor([2,0]))
        model=Expert(ns,es)
        p=model(x,torch.zeros(2,WIDTH))
        self.assertEqual(tuple(p.shape),(2,8))
        r={"aux":{"MOVE":{"mask":torch.tensor([False,False]),"y":torch.zeros(2,2)}}}
        self.assertEqual(float(aux_loss(p[:,6:],r,"MOVE")),0)
        (p[:,:6].sum()+aux_loss(p[:,6:],r,"MOVE")).backward()
        self.assertTrue(all(v.grad is None or torch.isfinite(v.grad).all().item() for v in model.parameters()))
    def test_coordinator(self):
        r={"id":"x","family":"test","x":(None,None,torch.tensor([3,5])),
           "y":torch.tensor([[.1,.2,0,.1,.2,0],[.5,.1,1,.5,.1,1]])}
        z=eval_predictions([r],{"x":r["y"].tolist()})
        self.assertEqual(z["enemy_regret_pp"],0)
        self.assertEqual(z["per_position"][0]["action"],5)
if __name__=="__main__":unittest.main()
