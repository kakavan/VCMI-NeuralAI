#!/usr/bin/env python3
"""G002E: audit frozen data, train 5 variants on 5 paired seeds; no engine calls."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import random
from statistics import mean,stdev
import subprocess
import time
import traceback
import torch
from audit029 import require,digest,dump,POLICIES
from audit_g001 import audit
from model_g001 import GNN,tensorize,best,load
from ranking_g002 import objective
from tie_g002 import select
from action_features033 import action_features,masked,NAMES,VARIANTS
from direct_gnn033 import DirectGNN

SNAPSHOT="bfc459081cc8516dee5a0c19f52bbd8c3ac7077b"
PREVIOUS_SHA="65d9b6cb3729e83bee83fc410fe428522267ccbcea5ccdc78c4bb681078947f4"
PREFIXES=tuple("research/control/reports/"+s for s in ("NIGHT029","NIGHT030","NIGHT031D"))
SEEDS=(31002,31003,31004,31005,31006)
EPOCHS=60
METRICS=("mse","enemy_loss_pct","own_loss_pct","enemy_regret_pp")

def evaluate(model,rows,variant):
    model.eval()
    result=[]
    with torch.no_grad():
        for r in rows:
            x,y=r["x"],r["y"]
            pred=model(x) if variant=="G002" else model(x,r["direct"][variant])
            require(pred.shape==y.shape and torch.isfinite(pred).all().item(),"prediction")
            i=x[2].tolist().index(select(pred,x[2])) if variant=="G002" else best(pred,x[2])
            e=(y[:,0]+y[:,3])/2;o=(y[:,1]+y[:,4])/2
            result.append({"id":r["id"],"family":r["family"],"action":int(x[2][i]),
                           "mse":float(((pred-y)**2).mean()),"enemy_loss_pct":float(e[i])*100,
                           "own_loss_pct":float(o[i])*100,"enemy_regret_pp":float(e.max()-e[i])*100})
    require(bool(result),"empty evaluation")
    return {"positions":len(result),**{k:mean(r[k] for r in result) for k in METRICS},"per_position":result}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--root",type=Path,required=True)
    a=p.parse_args()
    root=a.root.resolve()
    out=root/"data/learning033"/("G002E-"+time.strftime("%Y%m%dT%H%M%SZ",time.gmtime())+"-"+str(os.getpid()))
    out.mkdir(parents=True,exist_ok=False)
    report={"schema":1,"experiment":"G002E","status":"FAILED","snapshot":SNAPSHOT,"seeds":list(SEEDS),"epochs":EPOCHS,
            "variants":list(VARIANTS),"feature_names":list(NAMES),"new_battles":0,"promoted":False,
            "task_commit":subprocess.check_output(["git","-C",str(Path(__file__).parent),"rev-parse","HEAD"],text=True).strip(),
            "runs":[],"torch":str(torch.__version__)}
    rc=1
    try:
        torch.set_num_threads(2)
        torch.set_num_interop_threads(1)
        torch.use_deterministic_algorithms(True)
        states,ns,es,counts,duplicates=audit(root,SNAPSHOT,PREFIXES,49,(181,5251,21004),100,5)
        require(len(states)==181 and not duplicates,"frozen unique positions")
        candidates=[p for p in (root/"data/learning031").glob("G002-*/G002.pt") if digest(p)==PREVIOUS_SHA]
        require(len(candidates)==1,"exact G002 checkpoint")
        previous=load(candidates[0])
        rows=[];coverage=Counter()
        for r in states:
            g,l=r["graph"],r["label"]
            kind={a["action"]:a["type"] for a in l["labels"]}
            x=tensorize(g,ns,es)
            raw=action_features(g,kind)
            direct={v:torch.tensor(masked(raw,v),dtype=torch.float32) for v in VARIANTS}
            for z in raw:
                for k,v in zip(NAMES,z):coverage[k]+=int(v!=0)
            y=torch.tensor([[v for p in POLICIES for v in
                (a["by_policy"][p]["enemy_mean_pct"]/100,a["by_policy"][p]["own_mean_pct"]/100,
                 a["by_policy"][p]["wins"]/len(a["by_policy"][p]["outcomes"]))] for a in l["labels"]],dtype=torch.float32)
            require(y.shape==(len(x[2]),6) and torch.isfinite(y).all().item(),"target shape")
            rows.append({"id":l["id"],"family":r["family"],"split":l["split"],"root":r["root"],"x":x,"y":y,"direct":direct})
        dev=[r for r in rows if r["split"]=="development"]
        val=[r for r in rows if r["split"]=="validation"]
        require((len(dev),len(val))==(147,34),"frozen split")
        require(coverage["exchange_available"]==631,"expected 498 melee +133 shoot")
        report.update(audit=counts,positions=len(rows),development=len(dev),validation=len(val),
                      feature_nonzero_counts=dict(coverage),previous_model_sha256=PREVIOUS_SHA)
        dump(out/"dataset-index.json",[{k:r[k] for k in ("id","family","split","root")} for r in rows])
        report["dataset_index_sha256"]=digest(out/"dataset-index.json")
        torch.manual_seed(SEEDS[0]);original=GNN(ns,es)
        torch.manual_seed(SEEDS[0]);check=DirectGNN(ns,es,False)
        require(all(torch.equal(v,check.state_dict()[k]) for k,v in original.state_dict().items()),"A initialization")
        with torch.no_grad():
            require(all(torch.equal(original(r["x"]),check(r["x"],r["direct"]["A"])) for r in rows),"A forward parity")
        report["G002_reference"]=evaluate(previous,val,"G002")
        print("G002E_AUDIT_PASS",len(rows),sum(len(r["x"][2]) for r in rows),"FEATURE_COVERAGE",dict(coverage),flush=True)
        started=time.monotonic()
        for seed in SEEDS:
            for variant in VARIANTS:
                torch.manual_seed(seed)
                model=DirectGNN(ns,es,variant!="A")
                opt=torch.optim.AdamW(model.parameters(),lr=0.001,weight_decay=0.001)
                rng=random.Random(seed)
                run_start=time.monotonic()
                print("G002E_RUN_BEGIN",seed,variant,len(report["runs"])+1,"/25",flush=True)
                for ep in range(1,EPOCHS+1):
                    model.train();order=list(range(len(dev)));rng.shuffle(order);losses=[]
                    for i in order:
                        r=dev[i];opt.zero_grad()
                        loss=objective(model(r["x"],r["direct"][variant]),r["y"])
                        require(torch.isfinite(loss).item(),"loss finite")
                        loss.backward()
                        require(all(p.grad is None or torch.isfinite(p.grad).all().item() for p in model.parameters()),"gradient finite")
                        torch.nn.utils.clip_grad_norm_(model.parameters(),1.0)
                        opt.step();losses.append(float(loss.detach()))
                    if ep==1 or ep%10==0:
                        dt=time.monotonic()-run_start
                        print(f"G002E {seed} {variant} epoch {ep}/{EPOCHS} loss={mean(losses):.6f} run ETA~{dt/ep*(EPOCHS-ep):.1f}s",flush=True)
                result={"seed":seed,"variant":variant,"parameters":sum(p.numel() for p in model.parameters()),
                        "development":evaluate(model,dev,variant),"validation":evaluate(model,val,variant)}
                checkpoint=out/f"{variant}-{seed}.pt"
                torch.save({"schema":"G002E-experimental-v1","variant":variant,"seed":seed,"epochs":EPOCHS,
                            "node_schema":ns,"edge_schema":es,"feature_names":list(NAMES),"state_dict":model.state_dict()},checkpoint)
                saved=torch.load(checkpoint,map_location="cpu",weights_only=True)
                restored=DirectGNN(ns,es,variant!="A")
                restored.load_state_dict(saved["state_dict"],strict=True);restored.eval()
                with torch.no_grad():
                    require(all(torch.equal(model(r["x"],r["direct"][variant]),restored(r["x"],r["direct"][variant])) for r in rows),"checkpoint roundtrip")
                result.update(checkpoint_sha256=digest(checkpoint),elapsed_seconds=time.monotonic()-run_start)
                report["runs"].append(result)
                dump(out/"progress.json",report)
                print("G002E_RUN_DONE",seed,variant,json.dumps({k:result["validation"][k] for k in METRICS}),flush=True)
        require(len(report["runs"])==25,"run coverage")
        indexed={(r["seed"],r["variant"]):r for r in report["runs"]}
        report["summary"]={}
        for variant in VARIANTS:
            v=[indexed[s,variant]["validation"] for s in SEEDS]
            base=[indexed[s,"A"]["validation"] for s in SEEDS]
            padded=[indexed[s,"A0"]["validation"] for s in SEEDS]
            report["summary"][variant]={k:{"mean":mean(z[k] for z in v),"sd_across_seeds":stdev(z[k] for z in v),
                 "paired_delta_vs_A":[z[k]-q[k] for z,q in zip(v,base)],"paired_delta_vs_A0":[z[k]-q[k] for z,q in zip(v,padded)]} for k in METRICS}
        require(digest(candidates[0])==PREVIOUS_SHA,"G002 changed")
        report.update(status="ABLATION_COMPLETE",elapsed_training_seconds=time.monotonic()-started)
        rc=0
    except Exception as exc:
        traceback.print_exc()
        report.update(error_type=type(exc).__name__,error=str(exc))
    dump(out/"report.json",report)
    print("G002E_RESULT",report["status"],json.dumps(report.get("summary",{})),flush=True)
    print("REPORT",out/"report.json",flush=True)
    return rc

if __name__=="__main__":raise SystemExit(main())
