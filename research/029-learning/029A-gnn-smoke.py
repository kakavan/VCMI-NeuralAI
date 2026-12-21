#!/usr/bin/env python3
"""029A: small CPU typed message-passing regression smoke, not G001."""
import argparse
import ast
import hashlib
import json
from pathlib import Path
import statistics
import subprocess
import tempfile
import time
from audit029 import audit, dump, require, APPROVED, POLICIES, digest

HERE=Path(__file__).resolve().parent
EPOCHS=100
HIDDEN=32
SEED=29001

def publish(root,report):
    branch="research-results"
    path="research/control/reports/029A/"+report["run_id"]+"/report.json"
    payload=json.dumps(report,sort_keys=True,indent=2,allow_nan=False)+"\n"
    def git(cwd,*args):
        return subprocess.check_output(["git","-C",str(cwd),*args],text=True,timeout=180).strip()
    with tempfile.TemporaryDirectory(prefix="029A-publish-",dir=root/"data") as temp:
        clone=Path(temp)/"repo"
        subprocess.run(["git","clone","--single-branch","--branch",branch,"git@github.com:kakavan/VCMI-NeuralAI.git",str(clone)],check=True,timeout=180)
        require(git(clone,"branch","--show-current")==branch,"branch")
        dst=clone/path
        require(not dst.exists() or dst.read_text()==payload,"report conflict")
        if not dst.exists():
            dst.parent.mkdir(parents=True,exist_ok=True)
            dst.write_text(payload)
            git(clone,"add","--",path)
            require(git(clone,"diff","--cached","--name-only")==path,"staged paths")
            git(clone,"-c","user.name=VCMI Research Controller","-c","user.email=vcmi-research@users.noreply.github.com","commit","-m","029A: dataset audit and GNN smoke report")
            git(clone,"push","origin","HEAD:refs/heads/"+branch)
        git(clone,"fetch","origin",branch)
        require(git(clone,"show","FETCH_HEAD:"+path)==payload.strip(),"readback")
        print("PUBLISHED_COMMIT="+git(clone,"rev-parse","FETCH_HEAD"),flush=True)
        print("REPORT_PATH="+path,flush=True)

def learn(states,ns,es,out):
    import torch
    from torch import nn
    torch.set_num_threads(4)
    torch.manual_seed(SEED)
    torch.use_deterministic_algorithms(True)
    kinds=sorted(ns)
    rels=sorted(es)
    # Relations empty in every sample have no messages; do not infer missing widths.
    def tensorize(g,l):
        nodes={k:torch.tensor(g["nodes"][k],dtype=torch.float32) for k in kinds}
        edges={}
        for key in rels:
            if key not in g["edges"]: continue
            e=g["edges"][key]
            if not e["index"][0]: continue
            edges[key]=(torch.tensor(e["index"],dtype=torch.long),torch.tensor(e["attrs"],dtype=torch.float32).reshape(len(e["index"][0]),es[key]))
        y=[]
        for a in l["labels"]:
            row=[]
            for p in POLICIES:
                z=a["by_policy"][p]
                row.extend([z["enemy_mean_pct"]/100,z["own_mean_pct"]/100,z["wins"]/len(z["outcomes"])])
            y.append(row)
        return (nodes,edges,torch.tensor(g["active_action_ids"],dtype=torch.long),torch.tensor(y,dtype=torch.float32),l)
    data=[tensorize(g,l) for g,l in states]
    train=[x for x in data if x[-1]["split"]=="development"]
    val=[x for x in data if x[-1]["split"]=="validation"]
    class GNN(nn.Module):
        def __init__(self):
            super().__init__()
            self.enc=nn.ModuleDict({k:nn.Linear(ns[k],HIDDEN) for k in kinds})
            self.self_layers=nn.ModuleList(nn.ModuleDict({k:nn.Linear(HIDDEN,HIDDEN) for k in kinds}) for _ in range(2))
            self.msg=nn.ModuleList(nn.ModuleList(nn.Linear(HIDDEN+es[r],HIDDEN) for r in rels) for _ in range(2))
            self.out=nn.Sequential(nn.Linear(HIDDEN*(1+len(kinds)),64),nn.ReLU(),nn.Linear(64,6))
        def forward(self,x):
            nodes,edges,ids,_,_=x
            h={k:torch.relu(self.enc[k](nodes[k])) for k in kinds}
            for layer in range(2):
                agg={k:torch.zeros_like(h[k]) for k in kinds}
                count={k:torch.zeros((len(h[k]),1)) for k in kinds}
                for j,r in enumerate(rels):
                    if r not in edges: continue
                    src,_,dst=ast.literal_eval(r)
                    idx,e=edges[r]
                    m=self.msg[layer][j](torch.cat((h[src][idx[0]],e),1))
                    agg[dst].index_add_(0,idx[1],m)
                    count[dst].index_add_(0,idx[1],torch.ones((len(m),1)))
                h={k:torch.relu(self.self_layers[layer][k](h[k])+agg[k]/count[k].clamp_min(1)) for k in kinds}
            ctx=torch.cat([h[k].mean(0) for k in kinds]).expand(len(ids),-1)
            return self.out(torch.cat((h["Action"][ids],ctx),1))
    model=GNN()
    opt=torch.optim.Adam(model.parameters(),lr=0.003)
    # Equal weight per position, not per action. Validation not used to select epochs.
    constant=torch.stack([x[3].mean(0) for x in train]).mean(0)
    def metrics(rows,kind):
        values=[]
        regrets=[]
        with torch.no_grad():
            for x in rows:
                pred=model(x) if kind=="gnn" else constant.expand_as(x[3])
                y=x[3]
                require(torch.isfinite(pred).all().item(),"nonfinite prediction")
                values.append(((pred-y)**2).mean().item())
                for j in (0,3):
                    a=max(range(len(y)),key=lambda i:(float(pred[i,j]),-float(pred[i,j+1]),-i))
                    regrets.append(float(y[:,j].max()-y[a,j])*100)
        return {"mse":statistics.mean(values),"enemy_regret_mean_pp":statistics.mean(regrets)}
    initial=metrics(train,"gnn")
    baseline={"development":metrics(train,"constant"),"validation":metrics(val,"constant")}
    start=time.monotonic()
    for ep in range(1,EPOCHS+1):
        model.train()
        for x in train:
            opt.zero_grad()
            loss=((model(x)-x[3])**2).mean()
            require(torch.isfinite(loss).item(),"nonfinite loss")
            loss.backward()
            require(all(p.grad is None or torch.isfinite(p.grad).all().item() for p in model.parameters()),"nonfinite gradient")
            torch.nn.utils.clip_grad_norm_(model.parameters(),1.0)
            opt.step()
        if ep==1 or ep%10==0:
            elapsed=time.monotonic()-start
            print(f"EPOCH {ep}/{EPOCHS} train_mse={metrics(train,'gnn')['mse']:.6f} ETA~{elapsed/ep*(EPOCHS-ep):.1f}s",flush=True)
    model.eval()
    final={"development":metrics(train,"gnn"),"validation":metrics(val,"gnn")}
    checkpoint=out/"smoke-state.pt"
    torch.save({"state_dict":model.state_dict(),"node_schema":ns,"edge_schema":es,"policies":POLICIES,"hidden":HIDDEN,"seed":SEED,"epochs":EPOCHS},checkpoint)
    saved=torch.load(checkpoint,map_location="cpu",weights_only=True)
    restored=GNN()
    restored.load_state_dict(saved["state_dict"])
    restored.eval()
    with torch.no_grad():
        require(all(torch.equal(model(x),restored(x)) for x in data),"checkpoint roundtrip")
    return {"torch_version":str(torch.__version__),"epochs":EPOCHS,"parameter_count":sum(p.numel() for p in model.parameters()),
            "initial_train":initial,"constant":baseline,"final":final,"checkpoint_sha256":digest(checkpoint),
            "checkpoint_roundtrip":True,"train_loss_decreased":final["development"]["mse"]<initial["mse"],
            "elapsed_seconds":time.monotonic()-start}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--root",type=Path,required=True)
    p.add_argument("--publish",action="store_true")
    a=p.parse_args()
    root=a.root.resolve()
    run_id=time.strftime("%Y%m%dT%H%M%SZ",time.gmtime())+"-"+str(__import__("os").getpid())
    out=root/"data/learning029"/run_id
    out.mkdir(parents=True,exist_ok=False)
    r={"schema":1,"experiment":"029A","run_id":run_id,"source_archive_sha256":APPROVED["archive_sha256"],
       "task_commit":subprocess.check_output(["git","-C",str(HERE),"rev-parse","HEAD"],text=True).strip(),
       "dataset_audit":False,"training_completed":False,"new_battles":0}
    rc=1
    try:
        states,ns,es=audit(root)
        r.update(dataset_audit=True,positions=len(states),actions=sum(l["legal_actions"] for _,l in states),train_positions=11,validation_positions=4,node_schema=ns,edge_schema=es)
        print("DATASET_AUDIT_PASS",flush=True)
        try:
            import torch
        except ImportError:
            r["status"]="TORCH_UNAVAILABLE"
            print("TORCH_UNAVAILABLE: use separate CPU PyTorch environment; no automatic install",flush=True)
            rc=3
        else:
            r["learning"]=learn(states,ns,es,out)
            r["training_completed"]=True
            r["status"]="SMOKE_COMPLETE"
            rc=0
    except Exception as e:
        import traceback
        traceback.print_exc()
        r["status"]="AUDIT_OR_TRAINING_FAILED"
        r["error_type"]=type(e).__name__
    dump(out/"report.json",r)
    print("LOCAL_REPORT="+str(out/"report.json"),flush=True)
    if a.publish:
        try: publish(root,r)
        except Exception:
            import traceback
            traceback.print_exc()
            print("PUBLICATION_FAILED: report retained locally",flush=True)
            if rc==0: rc=2
    return rc

if __name__=="__main__":
    raise SystemExit(main())
