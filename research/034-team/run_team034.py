#!/usr/bin/env python3
"""TACTICAL TEAM R1: four specialists, matched generic ensemble control."""
import argparse
import json
import os
from pathlib import Path
import random
from statistics import mean
import subprocess
import sys
import time
import traceback
import torch
from torch import nn
from audit029 import require,digest,dump,POLICIES
from audit_team034 import audit
from model_g001 import tensorize,load
from direct_gnn033 import DirectGNN
from action_features033 import action_features,NAMES
from ranking_g002 import objective
from tie_g002 import select
from targets034 import ROLES,make_targets

SNAPSHOT="61cecc5dbf182d71424f47d0bbfbf4c5625dfc58"
G002_SHA="65d9b6cb3729e83bee83fc410fe428522267ccbcea5ccdc78c4bb681078947f4"
SEEDS=dict(zip(ROLES,(34001,34002,34003,34004)))
EPOCHS=60
AUX_WEIGHT=0.3
METRICS=("enemy_loss_pct","own_loss_pct","enemy_regret_pp","mse")

class Expert(DirectGNN):
    def __init__(self,ns,es):
        super().__init__(ns,es,True)
        old=self.out[-1]
        new=nn.Linear(old.in_features,8)
        with torch.no_grad():
            new.weight[:6].copy_(old.weight)
            new.bias[:6].copy_(old.bias)
        self.out[-1]=new

def eval_predictions(rows,by_id):
    detail=[]
    for r in rows:
        ids=r["x"][2];y=r["y"]
        pred=torch.tensor(by_id[r["id"]],dtype=torch.float32)
        require(pred.shape==y.shape and torch.isfinite(pred).all().item(),"prediction shape")
        action=select(pred,ids);i=ids.tolist().index(action)
        e=(y[:,0]+y[:,3])/2;o=(y[:,1]+y[:,4])/2
        detail.append({"id":r["id"],"family":r["family"],"action":action,"enemy_loss_pct":float(e[i])*100,
                       "own_loss_pct":float(o[i])*100,"enemy_regret_pp":float(e.max()-e[i])*100,
                       "mse":float(((pred-y)**2).mean())})
    require(bool(detail),"empty validation")
    return {"positions":len(detail),**{k:mean(r[k] for r in detail) for k in METRICS},"per_position":detail}

def aux_loss(pred,r,role):
    z=r["aux"][role];mask=z["mask"]
    if not bool(mask.any()):return pred.sum()*0
    return ((pred[mask]-z["y"][mask])**2).mean()

def worker(session,role,expected):
    torch.set_num_threads(4);torch.set_num_interop_threads(1)
    torch.use_deterministic_algorithms(True)
    path=session/"dataset.pt"
    require(digest(path)==expected,"dataset hash")
    data=torch.load(path,map_location="cpu",weights_only=True)
    require(data["snapshot"]==SNAPSHOT,"dataset snapshot")
    dev=[r for r in data["rows"] if r["split"]=="development"]
    val=[r for r in data["rows"] if r["split"]=="validation"]
    ns,es=data["ns"],data["es"]
    require(any(bool(r["aux"][role]["mask"].any()) for r in dev),"no role targets")
    for mode in ("generic","specialist"):
        seed=SEEDS[role]
        torch.manual_seed(seed)
        model=Expert(ns,es)
        opt=torch.optim.AdamW(model.parameters(),lr=0.001,weight_decay=0.001)
        rng=random.Random(seed);started=time.monotonic()
        for ep in range(1,EPOCHS+1):
            order=list(range(len(dev)));rng.shuffle(order);model.train();losses=[]
            for i in order:
                r=dev[i];opt.zero_grad()
                pred=model(r["x"],r["direct"])
                loss=objective(pred[:,:6],r["y"])
                if mode=="specialist":loss=loss+AUX_WEIGHT*aux_loss(pred[:,6:],r,role)
                require(torch.isfinite(loss).item(),"loss finite")
                loss.backward()
                require(all(p.grad is None or torch.isfinite(p.grad).all().item() for p in model.parameters()),"gradient finite")
                torch.nn.utils.clip_grad_norm_(model.parameters(),1.0);opt.step()
                losses.append(float(loss.detach()))
            if ep==1 or ep%10==0:
                dt=time.monotonic()-started
                print(f"{role} {mode} epoch {ep}/{EPOCHS} loss={mean(losses):.6f} ETA~{dt/ep*(EPOCHS-ep):.1f}s",flush=True)
        model.eval();predictions={};aux_errors=[];aux_count=0
        with torch.no_grad():
            for r in val:
                p=model(r["x"],r["direct"])
                require(torch.isfinite(p).all().item(),"finite prediction")
                predictions[r["id"]]=p[:,:6].tolist()
                mask=r["aux"][role]["mask"]
                if mode=="specialist" and bool(mask.any()):
                    aux_errors.extend(((p[mask,6:]-r["aux"][role]["y"][mask])**2).flatten().tolist())
                    aux_count+=int(mask.sum())
        ck=session/f"{role}-{mode}.pt"
        torch.save({"schema":"TACTICAL-TEAM-R1","role":role,"mode":mode,"seed":seed,"dataset_sha256":expected,
                    "ns":ns,"es":es,"feature_names":list(NAMES),"state_dict":model.state_dict()},ck)
        restored=Expert(ns,es)
        restored.load_state_dict(torch.load(ck,map_location="cpu",weights_only=True)["state_dict"],strict=True)
        restored.eval()
        with torch.no_grad():
            require(all(torch.equal(model(r["x"],r["direct"]),restored(r["x"],r["direct"])) for r in val),"checkpoint parity")
        dump(session/f"{role}-{mode}.json",{"role":role,"mode":mode,"seed":seed,"dataset_sha256":expected,
             "checkpoint_sha256":digest(ck),"parameters":sum(p.numel() for p in model.parameters()),
             "elapsed_seconds":time.monotonic()-started,"aux_validation_actions":aux_count,
             "aux_mse":mean(aux_errors) if aux_errors else None,"predictions":predictions,
             "validation":eval_predictions(val,predictions)})
        print("TEAM_EXPERT_DONE",role,mode,flush=True)
    require(digest(path)==expected,"dataset changed")

def prepare(root,session,report):
    states,ns,es,counts,duplicates=audit(root,SNAPSHOT,("research/control/reports/NIGHT032",),9,(69,3205,12820),50,15)
    require(len(states)==69 and not duplicates,"frozen unique positions")
    rows=[];coverage={role:{"development":0,"validation":0} for role in ROLES}
    candidates=[p for p in (root/"data/learning031").glob("G002-*/G002.pt") if digest(p)==G002_SHA]
    require(len(candidates)==1,"exact G002 checkpoint")
    old=load(candidates[0]);old_predictions={};old_error=None
    for r in states:
        g,l=r["graph"],r["label"];kind={a["action"]:a["type"] for a in l["labels"]}
        x=tensorize(g,ns,es)
        y=torch.tensor([[v for p in POLICIES for v in
            (a["by_policy"][p]["enemy_mean_pct"]/100,a["by_policy"][p]["own_mean_pct"]/100,
             a["by_policy"][p]["wins"]/len(a["by_policy"][p]["outcomes"]))] for a in l["labels"]],dtype=torch.float32)
        require(y.shape==(len(x[2]),6) and torch.isfinite(y).all().item(),"terminal target shape")
        aux=make_targets(r,POLICIES)
        for role in ROLES:
            z=aux[role]
            z["y"]=torch.tensor(z["y"],dtype=torch.float32);z["mask"]=torch.tensor(z["mask"],dtype=torch.bool)
            require(z["y"].shape==(len(x[2]),2) and torch.isfinite(z["y"]).all().item(),"aux target shape")
            coverage[role][l["split"]]+=int(z["mask"].sum())
        rows.append({"id":l["id"],"family":r["scenario"]["family_id"],"split":l["split"],"root":r["root"],"x":x,
                     "direct":torch.tensor(action_features(g,kind),dtype=torch.float32),"y":y,"aux":aux})
        if l["split"]=="validation" and old_error is None:
            try:ox=tensorize(g,old.ns,old.es)
            except ValueError as exc:
                old_error=str(exc);old_predictions.clear()
            else:
                with torch.no_grad():old_predictions[l["id"]]=old(ox).tolist()
    dev=[r for r in rows if r["split"]=="development"];val=[r for r in rows if r["split"]=="validation"]
    require((len(dev),len(val))==(51,18),"frozen split")
    require(not ({r["family"] for r in dev}&{r["family"] for r in val}),"family leakage")
    report.update(audit=counts,positions=len(rows),development=len(dev),validation=len(val),target_coverage=coverage,
                  G002_reference=eval_predictions(val,old_predictions) if old_error is None else {"unavailable":old_error})
    path=session/"dataset.pt"
    torch.save({"snapshot":SNAPSHOT,"ns":ns,"es":es,"rows":rows},path)
    report["dataset_sha256"]=digest(path)
    require(digest(candidates[0])==G002_SHA,"G002 changed")
    print("TEAM_DATASET_PASS",len(dev),len(val),"TARGET_COVERAGE",json.dumps(coverage),flush=True)
    return val,candidates[0]

def parent(root):
    torch.set_num_threads(1);torch.set_num_interop_threads(1)
    session=root/"data/learning034"/("TEAM-R1-"+time.strftime("%Y%m%dT%H%M%SZ",time.gmtime())+"-"+str(os.getpid()))
    session.mkdir(parents=True,exist_ok=False)
    report={"schema":1,"experiment":"TACTICAL_TEAM_R1","status":"FAILED","snapshot":SNAPSHOT,
            "seeds":SEEDS,"epochs":EPOCHS,"aux_weight":AUX_WEIGHT,"threads_per_worker":4,
            "new_battles":0,"promoted":False,"task_commit":subprocess.check_output(["git","-C",str(Path(__file__).parent),"rev-parse","HEAD"],text=True).strip()}
    procs={};rc=1
    try:
        val,old=prepare(root,session,report)
        dump(session/"progress.json",report)
        env=os.environ.copy()
        for k in ("OMP_NUM_THREADS","MKL_NUM_THREADS","OPENBLAS_NUM_THREADS"):env[k]="4"
        for role in ROLES:
            procs[role]=subprocess.Popen([sys.executable,"-u",str(Path(__file__).resolve()),"--session",str(session),
                 "--worker",role,"--dataset-sha",report["dataset_sha256"]],env=env)
        pending=set(procs)
        while pending:
            for role in sorted(pending):
                result=procs[role].poll()
                if result is None:continue
                require(result==0,f"{role} worker exit {result}")
                pending.remove(role)
                print("TEAM_WORKER_PASS",role,flush=True)
            if pending:time.sleep(2)
        report["experts"]={};report["ensembles"]={}
        for mode in ("generic","specialist"):
            results=[]
            for role in ROLES:
                v=json.loads((session/f"{role}-{mode}.json").read_text())
                require(v["role"]==role and v["mode"]==mode and v["seed"]==SEEDS[role] and v["dataset_sha256"]==report["dataset_sha256"],"worker identity")
                require(digest(session/f"{role}-{mode}.pt")==v["checkpoint_sha256"],"checkpoint hash")
                require(set(v["predictions"])=={r["id"] for r in val},"prediction coverage")
                require(v["validation"]==eval_predictions(val,v["predictions"]),"worker metric mismatch")
                results.append(v)
                report["experts"][f"{role}-{mode}"]={k:x for k,x in v.items() if k!="predictions"}
            ensemble={r["id"]:torch.stack([torch.tensor(v["predictions"][r["id"]],dtype=torch.float32) for v in results]).mean(0).tolist() for r in val}
            report["ensembles"][mode]=eval_predictions(val,ensemble)
        report["paired_specialist_minus_generic"]={k:report["ensembles"]["specialist"][k]-report["ensembles"]["generic"][k] for k in METRICS}
        require(digest(session/"dataset.pt")==report["dataset_sha256"] and digest(old)==G002_SHA,"source changed")
        report["status"]="TEAM_OFFLINE_COMPLETE";rc=0
    except Exception as exc:
        traceback.print_exc()
        report.update(error_type=type(exc).__name__,error=str(exc))
    finally:
        for p in procs.values():
            if p.poll() is None:p.terminate()
        for p in procs.values():
            try:p.wait(timeout=10)
            except subprocess.TimeoutExpired:p.kill();p.wait()
        dump(session/"report.json",report)
        print("TEAM_RESULT",report["status"],json.dumps(report.get("paired_specialist_minus_generic",{})),flush=True)
        print("REPORT",session/"report.json",flush=True)
    return rc

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--root",type=Path)
    p.add_argument("--session",type=Path)
    p.add_argument("--worker",choices=ROLES)
    p.add_argument("--dataset-sha")
    a=p.parse_args()
    if a.worker:
        require(a.session is not None and a.dataset_sha is not None,"worker args")
        worker(a.session,a.worker,a.dataset_sha)
    else:
        require(a.root is not None,"root")
        raise SystemExit(parent(a.root.resolve()))
