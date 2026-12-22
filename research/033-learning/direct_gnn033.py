"""G002E direct-head ablation; original encoder and aggregation unchanged."""
import ast
import torch
from torch import nn
from action_features033 import WIDTH

class DirectGNN(nn.Module):
    def __init__(self,ns,es,augmented=False,hidden=32):
        super().__init__()
        self.ns=ns;self.es=es;self.hidden=hidden
        self.kinds=sorted(ns);self.rels=sorted(es)
        self.enc=nn.ModuleDict({k:nn.Linear(ns[k],hidden) for k in self.kinds})
        self.self_layers=nn.ModuleList(nn.ModuleDict({k:nn.Linear(hidden,hidden) for k in self.kinds}) for _ in range(2))
        self.msg=nn.ModuleList(nn.ModuleList(nn.Linear(hidden+es[r],hidden) for r in self.rels) for _ in range(2))
        self.out=nn.Sequential(nn.Linear(hidden*(1+len(self.kinds)),64),nn.ReLU(),nn.Linear(64,6))
        self.augmented=augmented
        if augmented:
            old=self.out[0]
            new=nn.Linear(old.in_features+WIDTH,old.out_features)
            with torch.no_grad():
                new.weight[:,:old.in_features].copy_(old.weight)
                new.bias.copy_(old.bias)
            self.out[0]=new
    def forward(self,x,direct):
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
        parts=(h["Action"][ids],ctx,direct) if self.augmented else (h["Action"][ids],ctx)
        return self.out(torch.cat(parts,1))

