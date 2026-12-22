#!/usr/bin/env python3
"""Train G002 with within-position ranking on audited immutable night snapshot."""
import argparse
import json
from pathlib import Path
import random
import statistics
import subprocess
import sys
import time
from audit029 import require,digest,dump,POLICIES
from audit_g001 import audit
from ranking_g002 import objective
from bridge_g001b import MODEL_SHA
SNAPSHOT="bfc459081cc8516dee5a0c19f52bbd8c3ac7077b"
from model_g001 import GNN,tensorize,best,load
from tactical_policy028 import choose
import torch

SEED=31002
EPOCHS=60
THREADS=2

def mean(xs):return statistics.mean(xs)

def learn(states,ns,es,out,previous_path):
    torch.set_num_threads(THREADS)
    torch.set_num_interop_threads(1)
    torch.manual_seed(SEED)
    torch.use_deterministic_algorithms(True)
    previous=load(previous_path)
    rows=[]
    old_choices={}
    for r in states:
        g,l=r["graph"],r["label"]
        x=tensorize(g,ns,es)
        y=torch.tensor([[v for p in POLICIES for v in (a["by_policy"][p]["enemy_mean_pct"]/100,a["by_policy"][p]["own_mean_pct"]/100,a["by_policy"][p]["wins"]/len(a["by_policy"][p]["outcomes"]))] for a in l["labels"]],dtype=torch.float32)
        ids=g["active_action_ids"];kind={a["action"]:a["type"] for a in l["labels"]}
        ra=choose(g,ids,kind,"retaliation_aware",l["seed"],l["step"])
        with torch.no_grad():
            ox=tensorize(g,previous.ns,previous.es)
            old_choices[r['root']]=best(previous(ox),ox[2])
        rows.append((x,y,r,ids.index(l["baseline_action"]),ids.index(ra)))
    dev=[r for r in rows if r[2]["label"]["split"]=="development"]
    val=[r for r in rows if r[2]["label"]["split"]=="validation"]
    require(bool(dev) and bool(val),"split")
    model=GNN(ns,es)
    opt=torch.optim.AdamW(model.parameters(),lr=0.001,weight_decay=0.001)
    constant=torch.stack([r[1].mean(0) for r in dev]).mean(0)
    def evaluate(group):
        model.eval();details=[]
        with torch.no_grad():
            for x,y,r,af,ra in group:
                pred=model(x);require(torch.isfinite(pred).all().item(),"prediction finite")
                ids=x[2];truth=(y[:,0]+y[:,3])/2;own=(y[:,1]+y[:,4])/2
                oracle=best(y,ids)
                choices={"G002":best(pred,ids),"G001":old_choices[r["root"]],"attack_first":af,"retaliation_aware":ra,"constant":best(constant.expand_as(y),ids),"oracle":oracle}
                details.append({"id":r["label"]["id"],"family":r["family"],"mse":float(((pred-y)**2).mean()),"constant_mse":float(((constant-y)**2).mean()),"choices":{k:{"action":int(ids[i]),"enemy_loss_pct":float(truth[i])*100,"own_loss_pct":float(own[i])*100,"enemy_regret_pp":float(truth.max()-truth[i])*100} for k,i in choices.items()}})
        return {"positions":len(details),"mse":mean([r["mse"] for r in details]),"constant_mse":mean([r["constant_mse"] for r in details]),"policies":{k:{m:mean([r["choices"][k][m] for r in details]) for m in ("enemy_loss_pct","own_loss_pct","enemy_regret_pp")} for k in details[0]["choices"]},"per_position":details}
    initial=evaluate(dev)
    rng=random.Random(SEED);start=time.monotonic()
    for ep in range(1,EPOCHS+1):
        model.train()
        order=list(range(len(dev)));rng.shuffle(order);losses=[]
        for i in order:
            x,y,*_=dev[i]
            opt.zero_grad()
            loss=objective(model(x),y)
            require(torch.isfinite(loss).item(),"loss finite")
            loss.backward()
            require(all(p.grad is None or torch.isfinite(p.grad).all().item() for p in model.parameters()),"gradient finite")
            torch.nn.utils.clip_grad_norm_(model.parameters(),1.0)
            opt.step();losses.append(float(loss.detach()))
        if ep==1 or ep%5==0:
            dt=time.monotonic()-start
            print(f"EPOCH {ep}/{EPOCHS} loss={mean(losses):.6f} ETA~{dt/ep*(EPOCHS-ep):.1f}s",flush=True)
    # Validation evaluated only after predeclared training, not for model selection.
    final={"development":evaluate(dev),"validation":evaluate(val)}
    later=[r for r in val if r[2]["experiment"]=="NIGHT031D" and r[2]["session"]!="20261222T094834Z-1744487"]
    if later:final["later_validation"]=evaluate(later)
    checkpoint=out/"G002.pt"
    torch.save({"schema":"G001-v1","generation":"G002","state_dict":model.state_dict(),"node_schema":ns,"edge_schema":es,"hidden":32,"seed":SEED,"epochs":EPOCHS,"snapshot":SNAPSHOT,"policies":list(POLICIES)},checkpoint)
    restored=load(checkpoint)
    with torch.no_grad():
        require(all(torch.equal(model(r[0]),restored(r[0])) for r in rows),"checkpoint roundtrip")
    return {"torch_version":str(torch.__version__),"epochs":EPOCHS,"threads":THREADS,"parameters":sum(p.numel() for p in model.parameters()),"initial_dev_mse":initial["mse"],"final":final,"checkpoint_sha256":digest(checkpoint),"checkpoint_roundtrip":True,"elapsed_seconds":time.monotonic()-start}

def main():
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);a=p.parse_args()
    root=a.root.resolve()
    out=root/"data/learning031"/("G002-"+time.strftime("%Y%m%dT%H%M%SZ",time.gmtime())+"-"+str(__import__("os").getpid()))
    out.mkdir(parents=True,exist_ok=False)
    report={"schema":1,"experiment":"G002","snapshot":SNAPSHOT,"objective":"mse+0.1_enemy_rank+0.05_own_rank","previous_model_sha256":MODEL_SHA,"task_commit":subprocess.check_output(["git","-C",str(Path(__file__).resolve().parent),"rev-parse","HEAD"],text=True).strip(),"training_completed":False,"promoted":False,"new_battles":0}
    try:
        states,ns,es,counts,duplicates=audit(root,SNAPSHOT,("research/control/reports/NIGHT029","research/control/reports/NIGHT030","research/control/reports/NIGHT031D"),49,(181,5251,21004),100,5)
        candidates=[p for p in (root/'data/learning031').glob('G001-*/G001.pt') if digest(p)==MODEL_SHA]
        require(len(candidates)==1,'expected exact G001 comparator')
        inventory=[{k:x[k] for k in ("initial","root","family","experiment","session","batch")}|{"id":x["label"]["id"],"split":x["label"]["split"],"actions":x["label"]["legal_actions"]} for x in states]
        dump(out/"dataset-index.json",inventory)
        report.update(audit=counts,duplicate_exclusions=duplicates,positions=len(states),actions=sum(x["label"]["legal_actions"] for x in states),train_positions=sum(x["label"]["split"]=="development" for x in states),validation_positions=sum(x["label"]["split"]=="validation" for x in states),dataset_index_sha256=digest(out/"dataset-index.json"))
        print("DATASET_AUDIT_PASS",json.dumps({k:v for k,v in report.items() if k!="duplicate_exclusions"}),flush=True)
        report["learning"]=learn(states,ns,es,out,candidates[0])
        require(digest(candidates[0])==MODEL_SHA,"G001 changed")
        report.update(training_completed=True,status="OFFLINE_TRAINING_COMPLETE")
        rc=0
    except Exception as e:
        import traceback
        traceback.print_exc()
        report.update(status="FAILED",error_type=type(e).__name__,error=str(e))
        rc=1
    dump(out/"report.json",report)
    print("REPORT",out/"report.json",flush=True)
    print("G002_RESULT",json.dumps({k:v for k,v in report.items() if k!="learning"}),flush=True)
    if rc==0:
        print("VALIDATION",json.dumps({k:v for k,v in report["learning"]["final"]["validation"].items() if k!="per_position"}),flush=True)
    return rc
if __name__=="__main__":raise SystemExit(main())
