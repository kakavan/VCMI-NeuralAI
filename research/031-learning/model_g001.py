"""G001 typed graph action-value predictor, CPU PyTorch checkpoint interface."""
import ast
import torch
from torch import nn

class GNN(nn.Module):
    def __init__(self,ns,es,hidden=32):
        super().__init__()
        self.ns=ns;self.es=es;self.hidden=hidden
        self.kinds=sorted(ns);self.rels=sorted(es)
        self.enc=nn.ModuleDict({k:nn.Linear(ns[k],hidden) for k in self.kinds})
        self.self_layers=nn.ModuleList(nn.ModuleDict({k:nn.Linear(hidden,hidden) for k in self.kinds}) for _ in range(2))
        self.msg=nn.ModuleList(nn.ModuleList(nn.Linear(hidden+es[r],hidden) for r in self.rels) for _ in range(2))
        self.out=nn.Sequential(nn.Linear(hidden*(1+len(self.kinds)),64),nn.ReLU(),nn.Linear(64,6))
    def forward(self,x):
        nodes,edges,ids=x
        h={k:torch.relu(self.enc[k](nodes[k])) for k in self.kinds}
        for layer in range(2):
            agg={k:torch.zeros_like(h[k]) for k in self.kinds}
            count={k:torch.zeros((len(h[k]),1)) for k in self.kinds}
            for j,r in enumerate(self.rels):
                if r not in edges:continue
                src,_,dst=ast.literal_eval(r)
                idx,e=edges[r]
                m=self.msg[layer][j](torch.cat((h[src][idx[0]],e),1))
                agg[dst].index_add_(0,idx[1],m)
                count[dst].index_add_(0,idx[1],torch.ones((len(m),1)))
            h={k:torch.relu(self.self_layers[layer][k](h[k])+agg[k]/count[k].clamp_min(1)) for k in self.kinds}
        ctx=torch.cat([h[k].mean(0) for k in self.kinds]).expand(len(ids),-1)
        return self.out(torch.cat((h["Action"][ids],ctx),1))

def tensorize(g,ns,es):
    if set(g["nodes"])!=set(ns):raise ValueError("node schema")
    nodes={k:torch.tensor(g["nodes"][k],dtype=torch.float32) for k in sorted(ns)}
    if any(v.ndim!=2 or v.shape[1]!=ns[k] or not torch.isfinite(v).all() for k,v in nodes.items()):raise ValueError("node shape")
    edges={}
    for key,e in g["edges"].items():
        if not e["index"][0]:continue
        if key not in es:raise ValueError("untrained relation "+key)
        edges[key]=(torch.tensor(e["index"],dtype=torch.long),torch.tensor(e["attrs"],dtype=torch.float32).reshape(len(e["index"][0]),es[key]))
    ids=torch.tensor(g["active_action_ids"],dtype=torch.long)
    return nodes,edges,ids

def best(pred,ids):
    # Average two continuation policies. Enemy loss primary, own loss tie-breaker.
    if pred.ndim!=2 or pred.shape!=(len(ids),6) or not torch.isfinite(pred).all():raise ValueError("prediction")
    return max(range(len(ids)),key=lambda i:(float((pred[i,0]+pred[i,3])/2),-float((pred[i,1]+pred[i,4])/2),-int(ids[i])))

def load(path):
    saved=torch.load(path,map_location="cpu",weights_only=True)
    if saved["schema"]!="G001-v1":raise ValueError("checkpoint schema")
    model=GNN(saved["node_schema"],saved["edge_schema"],saved["hidden"])
    model.load_state_dict(saved["state_dict"],strict=True)
    model.eval()
    return model
