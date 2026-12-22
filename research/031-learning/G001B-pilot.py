#!/usr/bin/env python3
"""G001B: native full-battle technical pilot with independent action audit."""
import argparse
import fcntl
import gzip
import importlib.util
import json
import os
from pathlib import Path
import shutil
import statistics
import subprocess
import sys
import time
from bridge_g001b import Bridge,MODEL_SHA,require,digest
from infer_g001b import setup,choose
HERE=Path(__file__).resolve().parent
AUDIT=HERE.parent/"026-gym-audit"
sys.path.insert(0,str(AUDIT))
from canonical031 import verify_stream
from lesson_maps029 import BASE_SHA,private_map_dir

def module(name,file):
    spec=importlib.util.spec_from_file_location(name,AUDIT/file)
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
A=module("g001b_tactical","028A-tactical-pilot.py")
F,C,L=A.F,A.C,A.L
POLICIES=("attack_first","retaliation_aware","G001")
SEEDS=tuple(range(310101,310109))

def validate(path,policy,seed,target,model):
    raw=verify_stream(path)
    if policy!="G001":
        return dict(A.validate(path,"gym/ml-mini.vmap","StupidAI",policy,seed,{},target),canonical_evidence=raw)
    row=C.check(path)
    trace=[json.loads(l) for l in (path/"trace.jsonl").read_text().splitlines()]
    start=trace[0];result=trace[-1]
    require(start["map"]=="gym/ml-mini.vmap" and start["role"]=="attacker" and start["opponent"]=="StupidAI" and start["policy"]=="G001" and start["model_sha256"]==MODEL_SHA and row["seed"]==seed,"case metadata")
    require(start["army_config"]==dict(random_armies=True,random_army_value_min=target,random_army_value_max=target,random_army_target_var=20),"army configuration")
    require(result["exit_strategy"]=="process_boundary","exit strategy")
    with gzip.open(path/"observations.jsonl.gz","rb") as stream:
        for i,d in enumerate(trace[2:-1:2]):
            obs=json.loads(stream.readline())
            require(obs["active_action_ids"]==d["legal_ids"] and choose(model,obs)==d["chosen"],"independent model choice")
        require(bool(stream.readline()) and not stream.read(1),"frame coverage")
    ini={v["BATTLE_SIDE"]:v["ARMY_VALUE_NOW_REL0"] for v in trace[1]["players"]}
    end={v["BATTLE_SIDE"]:v["ARMY_VALUE_NOW_REL0"] for v in result["players_final"]}
    require(set(ini)==set(end)=={0,1} and min(ini.values())>0,"army values")
    terminal=row["completion"]=="terminal"
    return dict(row,policy=policy,army_target=target,frames=raw["frames"],canonical_evidence=raw,initial_own_value=ini[0],initial_enemy_value=ini[1],enemy_loss_pct=100*(ini[1]-end[1])/ini[1] if terminal else None,own_loss_pct=100*(ini[0]-end[0])/ini[0] if terminal else None)

def main():
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--preflight-only",action="store_true");p.add_argument("--reserve-gib",type=int,default=100);a=p.parse_args()
    root=a.root.resolve();lab=root/"programs/vcmi-gym026";gym=lab/"src";vc=gym/"vcmi";binpath=vc/"rel/bin";data=(binpath/"data").resolve()
    engine=lab/"venv313/bin/python"
    learning=root/"programs/vcmi-learning029/venv313/bin/python"
    require(Path(sys.prefix).resolve()==(root/"programs/vcmi-learning029/venv313").resolve(),"learning venv")
    matches=[p for p in (root/"data/learning031").glob("G001-*/G001.pt") if digest(p)==MODEL_SHA]
    require(len(matches)==1,"one exact G001 model required");checkpoint=matches[0]
    model=setup(checkpoint)
    # Test the actual bridge against the known fresh reference action before acquiring the engine lock.
    graph=root/"data/night029/20261222T094834Z-1744487/batch-000001/seed-2900265/dataset/graph.json"
    payload=graph.read_bytes();obs=json.loads(payload)
    require(digest(graph)=="d83913d995aea56e2237049404714b397e2112794b28e8a3b9392c21292f7a39","reference graph")
    bridge=Bridge(learning,checkpoint)
    try:require(bridge.choose(payload,obs["active_action_ids"])==choose(model,obs)==273,"reference decision")
    finally:bridge.close()
    print("G001_BRIDGE_PREFLIGHT_PASS",flush=True)
    if a.preflight_only:return 0
    require(a.reserve_gib>=20,"disk reserve")
    require(data==vc/"data","data path")
    for path,ref in ((gym,"9cdfe841ba9aa6f72a9508ec0c2eafff97efd99b"),(vc,"d5b2e438f2096acf8d9a23002c5e41459c1419ad")):
        require(subprocess.check_output(["git","-C",str(path),"rev-parse","HEAD"],text=True).strip()==ref,"source pin")
    require(F.digest(binpath/"libmlclient.so")=="9cfc966e21b7e8dff29b4258f2fc178bb28dd8b278575cbdaa170fc30dceba93","engine pin")
    source=gym/"maps/gym/ml-mini.vmap";require(F.digest(source)==BASE_SHA,"base map")
    bwrap=shutil.which("bwrap");require(bwrap is not None,"bubblewrap missing")
    reserve=a.reserve_gib*1024**3
    with (lab/"026C.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        out=root/"data/learning031"/("G001B-"+time.strftime("%Y%m%dT%H%M%SZ",time.gmtime())+"-"+str(os.getpid()))
        out.mkdir(parents=True,exist_ok=False)
        print("SESSION",out,flush=True)
        original=F.inventory(data)
        F.dump(out/"original-before.json",original)
        report={"schema":1,"experiment":"G001B","model_sha256":MODEL_SHA,"task_commit":subprocess.check_output(["git","-C",str(HERE),"rev-parse","HEAD"],text=True).strip(),"training_performed":False,"promoted":False,"planned_battles":26,"rows":[]}
        def gate():
            require(shutil.disk_usage(out).free>=reserve,"disk reserve")
            require(not (out/"STOP").exists(),"G001B STOP")
        rc=1
        try:
            gate()
            require(shutil.disk_usage(out).free>reserve+sum(v.get("size",0) for v in original.values()),"private data disk")
            slot=out/"private-data"
            subprocess.run(["cp","-a","--reflink=auto",str(data),str(slot)],check=True)
            shutil.copy2(source,private_map_dir(slot)/"ml-mini.vmap")
            probe=out/"probe";probe.mkdir()
            marker=".g001b-"+out.name
            require(not (data/marker).exists(),"probe collision")
            cmd=F.command(bwrap,data,slot,probe,[str(engine),"-c","from pathlib import Path;import sys;Path(sys.argv[1]).write_text('private')",str(data/marker)])
            st=L.invoke(cmd,F.env_for(probe,binpath,gym),probe/"process.log",30)
            require(st["returncode"]==0 and not any(st[k] for k in ("timeout","leftover_group","forced_cleanup","group_present_after_cleanup")),"namespace probe")
            require(not (data/marker).exists() and (slot/marker).read_text()=="private","namespace isolation")
            (slot/marker).unlink()
            os.chdir(gym)
            def run(seed,target,policy,tag):
                gate();case=out/f"seed-{seed}"/tag;case.mkdir(parents=True)
                args=[str(engine),"-u",str(AUDIT/"G001B-worker.py"),"--out",str(case/"battle"),"--seed",str(seed),"--max-steps","500","--map","gym/ml-mini.vmap","--opponent","StupidAI","--army-target",str(target),"--policy",policy]
                if policy=="G001":args+=["--model",str(checkpoint),"--learning-python",str(learning)]
                st=L.invoke(F.command(bwrap,data,slot,case,args),F.env_for(case,binpath,gym),case/"process.log",timeout=360)
                row=dict(st,seed=seed,policy=policy,tag=tag,target=target)
                try:
                    require(st["returncode"]==0 and not any(st[k] for k in ("timeout","leftover_group","forced_cleanup","group_present_after_cleanup")),"worker/lifecycle")
                    row.update(validate(case/"battle",policy,seed,target,model));row["status"]="PASS"
                except Exception as e:
                    row.update(status="FAILED",error=str(e))
                    F.dump(case/"supervisor.json",row);report["rows"].append(row);raise
                F.dump(case/"supervisor.json",row);report["rows"].append(row)
                print("BATTLE",len(report["rows"]),"/26",seed,tag,row["completion"],row["enemy_loss_pct"],row["own_loss_pct"],flush=True)
                F.dump(out/"progress.json",report)
                return row
            paired=[];repeats=[]
            for i,seed in enumerate(SEEDS):
                target=30000 if i<4 else 100000
                group={p:run(seed,target,p,p) for p in POLICIES}
                same=len({r["initial"] for r in group.values()})==1
                terminal=all(r["completion"]=="terminal" for r in group.values())
                paired.append({"seed":seed,"target":target,"initial_equal":same,"all_terminal":terminal})
                if i in (0,4):
                    repeat=run(seed,target,"G001","G001-repeat")
                    repeats.append({"seed":seed,"equal":repeat["fingerprint"]==group["G001"]["fingerprint"]})
            eligible={r["seed"] for r in paired if r["initial_equal"] and r["all_terminal"]}
            result={}
            for policy in POLICIES:
                rows=[r for r in report["rows"] if r["tag"]==policy and r["seed"] in eligible]
                result[policy]={"n":len(rows),"enemy_mean_pct":statistics.mean(r["enemy_loss_pct"] for r in rows) if rows else None,"own_mean_pct":statistics.mean(r["own_loss_pct"] for r in rows) if rows else None,"wins":sum(r["win"] is True for r in rows),"chosen_counts":{str(k):sum(r["chosen_counts"][str(k)] for r in rows) for k in range(5)}}
            report.update(status="NATIVE_PILOT_COMPLETE",pairs=paired,repeats=repeats,eligible_pairs=len(eligible),policies=result)
            rc=0
        except Exception as e:
            import traceback
            traceback.print_exc()
            report.update(status="FAILED",error=str(e))
        finally:
            report["original_data_unchanged"]=F.inventory(data)==original and F.digest(source)==BASE_SHA
            report["checkpoint_unchanged"]=digest(checkpoint)==MODEL_SHA
            if not report["original_data_unchanged"] or not report["checkpoint_unchanged"]:report["status"]="FAILED";rc=1
            F.dump(out/"report.json",report)
            print("G001B_RESULT",json.dumps({k:v for k,v in report.items() if k!="rows"}),flush=True)
            print("REPORT",out/"report.json",flush=True)
        return rc
if __name__=="__main__":raise SystemExit(main())
