#!/usr/bin/env python3
"""Experimental nightly Castle self-play with real weight updates after accepted batches."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import tarfile
import numpy as np
from castle_night004 import dump,validate,archive,GIB
from castle_team005 import train,save,load,forecasts,digest,require
from castle_data005 import bootstrap,read_batch

HERE=Path(__file__).resolve().parent
FIRST=360001
CAP=20000

def reserve(state):
    p=state/"next-seed.json"
    n=json.loads(p.read_text())["next_seed"] if p.exists() else FIRST
    require(type(n) is int and n>=FIRST and (n-FIRST)%8==0,"seed cursor")
    dump(p,{"next_seed":n+8});return n

def generation(state,out,x,y,g,number,commit):
    d=out/f"G{number:04d}";d.mkdir()
    t=time.monotonic()
    models,metrics=train(x,y,g,50050+number)
    model=d/"weights.json";save(model,models)
    require(np.array_equal(forecasts(x[:128],models),forecasts(x[:128],load(model))),"checkpoint prediction roundtrip")
    corpus=d/"experience.npz"
    np.savez_compressed(corpus,x=x,y=y,groups=g)
    for path in (model,corpus):
        with path.open("rb") as f:os.fsync(f.fileno())
    meta={"generation":number,"examples":len(x),"unique_graphs":len(set(g.tolist())),"task_commit":commit,
          "model":str(model.relative_to(state)),"model_sha256":digest(model),"corpus":str(corpus.relative_to(state)),
          "corpus_sha256":digest(corpus),"metrics":metrics,"seconds":time.monotonic()-t,"promoted":False}
    dump(d/"training.json",meta)
    dump(state/"latest.json",meta)
    print("CASTLE_GENERATION_TRAINED",number,"examples",len(x),"sha256",meta["model_sha256"],"seconds",round(meta["seconds"],2),flush=True)
    return meta

def recover(state,commit):
    m=json.loads((state/"latest.json").read_text())
    require(m["task_commit"]==commit,"resume requires same research commit")
    for k in ("model","corpus"):
        p=(state/m[k]).resolve()
        require(p.is_relative_to(state.resolve()) and digest(p)==m[k+"_sha256"],"resume checkpoint integrity")
    with np.load(state/m["corpus"],allow_pickle=False) as z:
        x,y,g=z["x"],z["y"],z["groups"]
    require(len(x)==len(y)==len(g)==m["examples"],"resume corpus")
    load(state/m["model"])
    return m,x,y,g

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--root",type=Path,required=True);p.add_argument("--hours",type=float,default=8);p.add_argument("--batches",type=int,default=0)
    p.add_argument("--cleanup-slots",action="store_true");a=p.parse_args()
    require(0<a.hours<=48 and a.batches>=0,"limits")
    root=a.root.resolve();store=root/"data/factions/castle";base=store/"counterfactuals";state=store/"selfplay005";state.mkdir(parents=True,exist_ok=True)
    commit=subprocess.check_output(["git","-C",str(HERE),"rev-parse","HEAD"],text=True).strip()
    with (state/"night.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        require((state/"next-seed.json").exists() or not any(base.glob("CASTLE-005-*")),"missing seed cursor")
        session=time.strftime("%Y%m%dT%H%M%SZ",time.gmtime())+"-"+str(os.getpid());out=state/session;out.mkdir()
        summary={"schema":1,"experiment":"CASTLE-SELFPLAY-0.5","session":session,"task_commit":commit,"status":"RUNNING",
                 "batches":[],"generations":[],"totals":{"battles":0,"decisions":0,"roots":0,"actions":0},"training":True,"promoted":False}
        started=time.monotonic();rc=0
        dump(out/"summary.json",summary)
        try:
            require(not (state/"STOP").exists(),"STOP marker exists; remove only for intentional restart")
            require(shutil.disk_usage(state).free>=100*GIB,"disk reserve")
            if (state/"latest.json").exists():
                meta,x,y,g=recover(state,commit)
            else:
                x,y,g=bootstrap(root);require(len(x)==396,"initial dataset size")
                meta=generation(state,out,x,y,g,1,commit)
            summary["generations"].append(meta);dump(out/"summary.json",summary)
            while True:
                if (state/"STOP").exists():summary["status"]="STOP_REQUESTED";break
                if time.monotonic()-started>=a.hours*3600 or (a.batches and len(summary["batches"])>=a.batches):summary["status"]="LIMIT_REACHED";break
                if shutil.disk_usage(state).free<100*GIB:summary["status"]="DISK_RESERVE";break
                seed=reserve(state);run_id=f"{session}-{seed}";batch=base/f"CASTLE-005-{run_id}";model=state/meta["model"]
                require(digest(model)==meta["model_sha256"],"frozen model hash")
                entry={"first_seed":seed,"batch":str(batch),"generation":meta["generation"],"model_sha256":meta["model_sha256"],"status":"RUNNING"}
                summary["batches"].append(entry);dump(out/"summary.json",summary)
                t=time.monotonic();print("SELFPLAY_BATCH_BEGIN",seed,seed+7,"generation",meta["generation"],flush=True)
                proc=subprocess.run([sys.executable,"-u",str(HERE/"castle_pilot005.py"),"--root",str(root),"--first-seed",str(seed),"--run-id",run_id,"--model",str(model)])
                require(proc.returncode==0,f"selfplay batch failed: {proc.returncode} {batch}")
                r=json.loads((batch/"report.json").read_text())
                metrics=validate(r,seed,commit);require(r["model_sha256"]==meta["model_sha256"] and digest(model)==meta["model_sha256"],"batch model hash")
                xx,yy,gg,analysis=read_batch(batch,r,neural=True)
                dest=out/f"batch-{seed}.tar.gz";sha=archive(batch,dest,r)
                entry.update(status="BATTLES_ACCEPTED",archive=dest.name,sha256=sha,**metrics,new_examples=len(xx),analysis=analysis)
                for k in summary["totals"]:summary["totals"][k]+=metrics[k]
                dump(out/"summary.json",summary)
                x=np.concatenate((x,xx));y=np.concatenate((y,yy));g=np.concatenate((g,gg))
                if len(x)>CAP:
                    # Preserve the approved bootstrap data; cap the rolling self-play experience.
                    keep=np.r_[np.arange(396),np.arange(len(x)-(CAP-396),len(x))]
                    x,y,g=x[keep],y[keep],g[keep]
                new=generation(state,out,x,y,g,meta["generation"]+1,commit)
                require(new["model_sha256"]!=meta["model_sha256"],"weights did not change")
                meta=new;summary["generations"].append(meta)
                entry.update(status="TRAINED",next_generation=meta["generation"],next_model_sha256=meta["model_sha256"],elapsed_seconds=time.monotonic()-t)
                dump(out/"summary.json",summary)
                if a.cleanup_slots:
                    for s in range(seed,seed+8):
                        lane=batch/f"seed-{s}";slot=lane/"private-data"
                        require(slot.is_dir() and not slot.is_symlink() and slot.resolve().parent==lane.resolve() and lane.resolve().parent==batch.resolve(),"unsafe slot cleanup")
                        shutil.rmtree(slot)
                    entry["private_slots_removed"]=True;dump(out/"summary.json",summary)
                print("SELFPLAY_BATCH_TRAINED",seed,summary["totals"],"generation",meta["generation"],"free_GiB",round(shutil.disk_usage(state).free/GIB,1),flush=True)
        except (Exception,KeyboardInterrupt) as e:
            summary.update(status="FAILED",error=repr(e));rc=1
            if summary["batches"] and summary["batches"][-1]["status"]=="RUNNING":summary["batches"][-1]["status"]="FAILED"
            import traceback;traceback.print_exc()
        finally:
            summary["elapsed_seconds"]=time.monotonic()-started;dump(out/"summary.json",summary)
            final=out/"morning.tar.gz";tmp=out/"morning.tmp"
            with tarfile.open(tmp,"w:gz",compresslevel=3) as tar:
                tar.add(out/"summary.json",arcname="summary.json")
                for e in summary["batches"]:
                    p=Path(e["batch"])/"report.json"
                    if p.is_file():tar.add(p,arcname=f"batch-{e['first_seed']}/report.json")
                for gen in summary["generations"]:
                    path=(state/gen["model"]).parent/"training.json"
                    if path.is_file():tar.add(path,arcname=f"generation-{gen['generation']:04d}/training.json")
            os.replace(tmp,final)
            print("SELFPLAY_END",summary["status"],summary["totals"],"ARCHIVE",final,flush=True)
        return rc

if __name__=="__main__":raise SystemExit(main())
