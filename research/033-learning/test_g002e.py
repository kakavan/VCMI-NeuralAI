import unittest
import torch
from action_features033 import action_features,masked,WIDTH,RELATIONS
from direct_gnn033 import DirectGNN
from model_g001 import GNN

def graph():
    g={"nodes":{"Unit":[[0.],[0.],[0.]],"Action":[[0.],[0.],[0.]],"Player":[[0.],[0.]]},"active_action_ids":[2,0,1],"edges":{}}
    def edge(key,src,dst,attrs):g["edges"][str(key)]={"index":[src,dst],"attrs":attrs}
    edge(("Action","By","Unit"),[0],[0],[[]])
    edge(("Player","Owns","Unit"),[0,1,1],[0,1,2],[[],[],[]])
    edge(("Unit","IsMeleedBy","Action"),[1],[0],[[0.,1.]])
    edge(("Unit","MeleeDmg","Unit"),[0],[1],[[.1,.02,-.5,-.1,.08]])
    edge(("Unit","IsShotBy","Action"),[],[],[])
    edge(("Unit","ShootDmg","Unit"),[],[],[])
    edge(RELATIONS[0],[1,1,2],[2,2,2],[[],[],[]])
    edge(RELATIONS[1],[],[],[])
    return g

class Tests(unittest.TestCase):
    def test_features(self):
        r=action_features(graph(),{0:3,1:0,2:2})
        self.assertEqual(len(r),3)
        self.assertEqual(r[1][:6],[1.,-.1,-.02,.5,.1,.08])
        self.assertEqual(r[0][:6],[0.]*6)
        self.assertEqual(r[0][6:10],[1.,2/3,1.,0.])
        self.assertEqual(r[0][10:],[0.]*4)
    def test_masks(self):
        row=[[1.]*WIDTH]
        self.assertEqual(masked(row,"A0"),[[0.]*WIDTH])
        self.assertEqual(sum(masked(row,"B")[0]),6)
        self.assertEqual(sum(masked(row,"C")[0]),WIDTH-6)
        self.assertEqual(masked(row,"D"),row)
    def test_missing_damage(self):
        g=graph();g["edges"][str(("Unit","MeleeDmg","Unit"))]={"index":[[],[]],"attrs":[]}
        with self.assertRaises((ValueError,KeyError)):action_features(g,{0:3,1:0,2:2})
    def test_model(self):
        ns={"Unit":1,"Action":1};es={str(("Unit","Has","Action")):0}
        x=({"Unit":torch.ones(2,1),"Action":torch.ones(3,1)},
           {next(iter(es)):(torch.tensor([[0,1],[0,1]]),torch.empty(2,0))},torch.tensor([2,0]))
        z=torch.zeros(2,WIDTH)
        torch.manual_seed(7);a=GNN(ns,es)
        torch.manual_seed(7);b=DirectGNN(ns,es,False)
        self.assertTrue(torch.equal(a(x),b(x,z)))
        c=DirectGNN(ns,es,True);y=c(x,z)
        self.assertEqual(tuple(y.shape),(2,6))
        y.sum().backward()
        self.assertTrue(all(p.grad is None or torch.isfinite(p.grad).all().item() for p in c.parameters()))

if __name__=="__main__":unittest.main()
