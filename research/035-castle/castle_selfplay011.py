#!/usr/bin/env python3
"""A/B Castle self-play. Separate corpora and atomic pair of checkpoints."""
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
import traceback
import numpy as np
from castle_night004 import dump,archive,GIB
from castle_validate007 import accepted_report,validate
from castle_team007 import train,save,load,forecasts,digest,require
from castle_bootstrap007 import bootstrap
from castle_data007 import read_batch
from castle_ab007 import TEAMS,BOOT,append_experience,batch_score
from castle_migrate008 import migrate
from castle_publish009 import try_publish

HERE=Path(__file__).resolve().parent
FIRST=390001

def reserve(state):
    p=state/"next-seed.json"
    n=json.loads(p.read_text())["next_seed"] if p.exists() else FIRST
    require(type(n) is int and n>=FIRST and (n-FIRST)%8==0,"seed cursor")
    dump(p,{"next_seed":n+8})
    return n

def generation(state,out,corpora,number,commit,previous=None):
    d=out/f"G{number:04d}";d.mkdir()
    t=time.monotonic()
    meta={"generation":number,"task_commit":commit,"teams":{},"promoted":False}
    for i,team in enumerate(TEAMS):
        x,y,g=corpora[team]
        td=d/team;td.mkdir()
        models,metrics=train(x,y,g,60050+10*number+100000*i)
        model=td/"weights.json";save(model,models)
        require(np.array_equal(forecasts(x[:128],models),forecasts(x[:128],load(model))),"checkpoint prediction roundtrip")
        corpus=td/"experience.npz"
        np.savez_compressed(corpus,x=x,y=y,groups=g)
        for path in (model,corpus):
            with path.open("rb") as f:os.fsync(f.fileno())
        m={"examples":len(x),"unique_graphs":len(set(g.tolist())),
           "model":str(model.relative_to(state)),"model_sha256":digest(model),
           "corpus":str(corpus.relative_to(state)),"corpus_sha256":digest(corpus),"metrics":metrics}
        if previous is not None:
            require(m["model_sha256"]!=previous["teams"][team]["model_sha256"],"team weights unchanged")
        meta["teams"][team]=m
        dump(td/"training.json",m)
        print("CASTLE_TEAM_TRAINED",team,number,"examples",len(x),"sha256",m["model_sha256"],flush=True)
    require(meta["teams"]["A"]["model_sha256"]!=meta["teams"]["B"]["model_sha256"],"identical teams")
    meta["seconds"]=time.monotonic()-t
    dump(d/"training.json",meta)
    # Publish both only after both are complete. No partially updated team pair.
    dump(state/"latest.json",meta)
    return meta

def recover(state,commit):
    m=json.loads((state/"latest.json").read_text())
    require(m["task_commit"] in (commit,"afdb0400c1b6e7574625c001208873cca09d12ed","18679dbd57f5b44f8b9948c02ccd98c8b69550ec","8ffd73563b0e7c43bf5c6a8b0b7dfafaba4038f9") and set(m["teams"])==set(TEAMS),"resume requires compatible research commit")
    corpora={}
    for team in TEAMS:
        v=m["teams"][team]
        for k in ("model","corpus"):
            p=(state/v[k]).resolve()
            require(p.is_relative_to(state.resolve()) and digest(p)==v[k+"_sha256"],"resume checkpoint integrity")
        with np.load(state/v["corpus"],allow_pickle=False) as z:
            x,y,g=z["x"],z["y"],z["groups"]
        require(len(x)==len(y)==len(g)==v["examples"] and len(x)>=BOOT,"resume corpus")
        require(x.ndim==2 and y.shape==(len(x),10) and np.isfinite(x).all() and np.isfinite(y).all(),"resume shape")
        load(state/v["model"])
        corpora[team]=(x,y,g)
    require(m["teams"]["A"]["model_sha256"]!=m["teams"]["B"]["model_sha256"],"identical teams")
    return m,corpora

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--root",type=Path,required=True);p.add_argument("--hours",type=float,default=8);p.add_argument("--batches",type=int,default=0)
    p.add_argument("--cleanup-slots",action="store_true");a=p.parse_args()
    require(0<a.hours<=48 and a.batches>=0,"limits")
    root=a.root.resolve();store=root/"data/factions/castle";base=store/"counterfactuals";state=store/"selfplay008";state.mkdir(parents=True,exist_ok=True)
    commit=subprocess.check_output(["git","-C",str(HERE),"rev-parse","HEAD"],text=True).strip()
    with (state/"night.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        require((state/"next-seed.json").exists() or not any(base.glob("CASTLE-008-*")),"missing seed cursor")
        session=time.strftime("%Y%m%dT%H%M%SZ",time.gmtime())+"-"+str(os.getpid());out=state/session;out.mkdir()
        summary={"schema":1,"experiment":"CASTLE-AB-0.8","session":session,"task_commit":commit,"status":"RUNNING",
                 "batches":[],"generations":[],"totals":{"battles":0,"decisions":0,"roots":0,"actions":0},"training":True,"promoted":False}
        started=time.monotonic();rc=0
        dump(out/"summary.json",summary)
        try:
            require(not (state/"STOP").exists(),"STOP marker exists; remove only for intentional restart")
            require(shutil.disk_usage(state).free>=100*GIB,"disk reserve")
            if (state/"latest.json").exists():
                meta,corpora=recover(state,commit)
            else:
                raise RuntimeError("existing SELFPLAY008 checkpoint required")
            summary["generations"].append(meta);dump(out/"summary.json",summary)
            try_publish(state,HERE.parents[1])
            while True:
                if (state/"STOP").exists():summary["status"]="STOP_REQUESTED";break
                if time.monotonic()-started>=a.hours*3600 or (a.batches and len(summary["batches"])>=a.batches):summary["status"]="LIMIT_REACHED";break
                if shutil.disk_usage(state).free<100*GIB:summary["status"]="DISK_RESERVE";break
                seed=reserve(state);run_id=f"{session}-{seed}";batch=base/f"CASTLE-008-{run_id}"
                models={team:state/meta["teams"][team]["model"] for team in TEAMS}
                hashes={team:meta["teams"][team]["model_sha256"] for team in TEAMS}
                require({k:digest(v) for k,v in models.items()}==hashes,"frozen model hashes")
                entry={"first_seed":seed,"batch":str(batch),"generation":meta["generation"],"model_sha256":hashes,"status":"RUNNING"}
                summary["batches"].append(entry);dump(out/"summary.json",summary)
                t=time.monotonic();print("AB_BATCH_BEGIN",seed,seed+7,"generation",meta["generation"],flush=True)
                proc=subprocess.run([sys.executable,"-u",str(HERE/"castle_pilot011.py"),"--root",str(root),"--first-seed",str(seed),"--run-id",run_id,
                                     "--model-a",str(models["A"]),"--model-b",str(models["B"])])
                require(proc.returncode==0,f"AB batch failed: {proc.returncode} {batch}")
                r=json.loads((batch/"report.json").read_text())
                original_report=r
                r=accepted_report(original_report,batch,seed)
                metrics=validate(r,seed,commit,set(r['accepted_seeds']))
                entry['excluded_seeds']=r['excluded_seeds']
                entry['accepted_seeds']=r['accepted_seeds']
                entry["qwen"]={k:v for k,v in original_report["qwen"].items() if k not in ("menu","response")}
                entry["qwen"]["verified_actions"]=sum(len(z.get("qwen_actions",[])) for z in r["roots"])
                require(r["model_sha256"]==hashes and {k:digest(v) for k,v in models.items()}==hashes,"batch model hashes")
                xx,yy,gg,owners,analysis=read_batch(batch,r,neural=True)
                score=batch_score(r)
                dest=out/f"batch-{seed}.tar.gz";sha=archive(batch,dest,r)
                entry.update(status="BATTLES_ACCEPTED",archive=dest.name,sha256=sha,**metrics,
                             new_examples={team:int((owners==team).sum()) for team in TEAMS},analysis=analysis,competition=score)
                for k in summary["totals"]:summary["totals"][k]+=metrics[k]
                dump(out/"summary.json",summary)
                corpora={team:append_experience(corpora[team],xx,yy,gg,owners,team) for team in TEAMS}
                meta=generation(state,out,corpora,meta["generation"]+1,commit,previous=meta)
                summary["generations"].append(meta)
                entry.update(status="TRAINED",next_generation=meta["generation"],
                             next_model_sha256={k:v["model_sha256"] for k,v in meta["teams"].items()},elapsed_seconds=time.monotonic()-t)
                dump(out/"summary.json",summary)
                try_publish(state,HERE.parents[1])
                if a.cleanup_slots:
                    for s in r["accepted_seeds"]:
                        lane=batch/f"seed-{s}";slot=lane/"private-data"
                        require(slot.is_dir() and not slot.is_symlink() and slot.resolve().parent==lane.resolve() and lane.resolve().parent==batch.resolve(),"unsafe slot cleanup")
                        shutil.rmtree(slot)
                    entry["private_slots_removed"]=True;dump(out/"summary.json",summary)
                print("AB_BATCH_TRAINED",seed,"Qwen",entry["qwen"]["status"],"verified",entry["qwen"]["verified_actions"],"excluded",entry["excluded_seeds"],"generation",meta["generation"],"A wins",score["A"]["wins"],"B wins",score["B"]["wins"],
                      "total",summary["totals"],"elapsed_min",round((time.monotonic()-started)/60,1),
                      "remaining_min",round(max(0,a.hours*3600-(time.monotonic()-started))/60,1),
                      "free_GiB",round(shutil.disk_usage(state).free/GIB,1),flush=True)
        except (Exception,KeyboardInterrupt) as e:
            summary.update(status="FAILED",error=repr(e));rc=1
            if summary["batches"] and summary["batches"][-1]["status"]=="RUNNING":summary["batches"][-1]["status"]="FAILED"
            traceback.print_exc()
        finally:
            summary["elapsed_seconds"]=time.monotonic()-started;dump(out/"summary.json",summary)
            final=out/"morning.tar.gz";tmp=out/"morning.tmp"
            with tarfile.open(tmp,"w:gz",compresslevel=3) as tar:
                tar.add(out/"summary.json",arcname="summary.json")
                for e in summary["batches"]:
                    p=Path(e["batch"])/"report.json"
                    if p.is_file():tar.add(p,arcname=f"batch-{e['first_seed']}/report.json")
                for gen in summary["generations"]:
                    for team,v in gen["teams"].items():
                        path=state/v["model"]
                        tar.add(path.parent/"training.json",arcname=f"generation-{gen['generation']:04d}/{team}/training.json")
            os.replace(tmp,final)
            print("AB_END",summary["status"],summary["totals"],"ARCHIVE",final,flush=True)
        return rc

if __name__=="__main__":raise SystemExit(main())
