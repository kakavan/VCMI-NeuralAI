#!/usr/bin/env python3
"""Castle 0.1 bounded technical self-play control; not neural training."""
import argparse
import fcntl
import gzip
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import traceback
HERE=Path(__file__).resolve().parent
AUDIT=HERE.parent/"026-gym-audit"
sys.path.insert(0,str(AUDIT))
from castle_common import scenario,make_map,validate_records,require,KNOWLEDGE
from castle_bridge002 import MODEL_SHA,validate_prediction
from castle_preflight002 import preflight
from lesson_maps029 import BASE_SHA,private_map_dir,digest
def module(name,file):
    spec=importlib.util.spec_from_file_location(name,AUDIT/file)
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
A=module("castle_tactical","028A-tactical-pilot.py")
F,L=A.F,A.L
def main():
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);a=p.parse_args()
    root=a.root.resolve();lab=root/"programs/vcmi-gym026";gym=lab/"src";vc=gym/"vcmi";binpath=vc/"rel/bin";data=(binpath/"data").resolve()
    engine=lab/"venv313/bin/python"
    require(data==vc/"data","data path")
    for path,ref in ((gym,"9cdfe841ba9aa6f72a9508ec0c2eafff97efd99b"),(vc,KNOWLEDGE["source_commit"])):
        require(subprocess.check_output(["git","-C",str(path),"rev-parse","HEAD"],text=True).strip()==ref,"source pin")
    require(digest(binpath/"libmlclient.so")=="9cfc966e21b7e8dff29b4258f2fc178bb28dd8b278575cbdaa170fc30dceba93","engine pin")
    require(subprocess.check_output(["git","-C",str(vc),"hash-object",KNOWLEDGE["source_path"]],text=True).strip()==KNOWLEDGE["source_blob"],"creature config pin")
    source=gym/"maps/gym/ml-mini.vmap";require(digest(source)==BASE_SHA,"base map")
    bwrap=shutil.which("bwrap");require(bwrap is not None,"bubblewrap missing")
    models=[p for p in (root/"data/learning031").glob("G002-*/G002.pt") if digest(p)==MODEL_SHA]
    require(len(models)==1,"exact G002 checkpoint")
    model=models[0];learning=root/"programs/vcmi-export-g001/venv313/bin/python"
    require(learning.is_file(),"learning python")
    base=root/"data/factions/castle/compatibility";base.mkdir(parents=True,exist_ok=True)
    with (lab/"026C.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        out=base/("CASTLE-002a-"+time.strftime("%Y%m%dT%H%M%SZ",time.gmtime())+"-"+str(os.getpid()))
        out.mkdir()
        original=F.inventory(data)
        report={"schema":1,"experiment":"CASTLE-0.2","faction":"castle","status":"FAILED","training":False,"model_sha256":MODEL_SHA,"faction_training_eligible":False,
                "task_commit":subprocess.check_output(["git","-C",str(HERE),"rev-parse","HEAD"],text=True).strip(),"rows":[]}
        rc=1
        try:
            report["neural_preflight"]=preflight(root,learning,model)
            F.dump(out/"progress.json",report)
            print("CASTLE_NEURAL_PREFLIGHT_PASS",report["neural_preflight"],flush=True)
            require(shutil.disk_usage(out).free>100*1024**3+sum(x.get("size",0) for x in original.values()),"disk reserve")
            slot=out/"private-data"
            subprocess.run(["cp","-a","--reflink=auto",str(data),str(slot)],check=True)
            sc=scenario();sc["map_sha256"]=make_map(source,out/"castle.vmap",sc)
            F.dump(out/"scenario.json",sc);F.dump(out/"knowledge.json",KNOWLEDGE)
            shutil.copy2(out/"castle.vmap",private_map_dir(slot)/"ml-mini.vmap")
            probe=out/"probe";probe.mkdir()
            marker=".castle-"+out.name
            require(not (data/marker).exists(),"probe collision")
            cmd=F.command(bwrap,data,slot,probe,[str(engine),"-c","from pathlib import Path;import sys;Path(sys.argv[1]).write_text('private')",str(data/marker)])
            st=L.invoke(cmd,F.env_for(probe,binpath,gym),probe/"process.log",30)
            require(st["returncode"]==0 and not any(st[k] for k in ("timeout","leftover_group","forced_cleanup","group_present_after_cleanup")),"namespace probe")
            require(not (data/marker).exists() and (slot/marker).read_text()=="private","namespace isolation")
            (slot/marker).unlink()
            os.chdir(gym)
            af,ra="attack_first","retaliation_aware"
            plan=[(seed,left,right) for seed in (350003,350004) for left,right in ((ra,ra),("G002","G002"),("G002",ra),(ra,"G002"))]
            for i,(seed,left,right) in enumerate(plan,1):
                require(shutil.disk_usage(out).free>=100*1024**3,"disk reserve")
                case=out/f"battle-{i:02d}";case.mkdir()
                env=F.env_for(case,binpath,gym)
                env["PYTHONPATH"]=str(AUDIT)+":"+env.get("PYTHONPATH","")
                args=[str(engine),"-u",str(HERE/"castle_dual002.py"),"--out",str(case/"battle"),"--seed",str(seed),"--left",left,"--right",right,"--learning-python",str(learning),"--model",str(model)]
                st=L.invoke(F.command(bwrap,data,slot,case,args),env,case/"process.log",timeout=360)
                row=dict(st,seed=seed,left=left,right=right,status="FAILED");report["rows"].append(row)
                F.dump(case/"supervisor.json",row)
                if st["returncode"]!=0 or any(st[k] for k in ("timeout","leftover_group","forced_cleanup","group_present_after_cleanup")):
                    row["worker_log_tail"]=(case/"process.log").read_text(errors="replace")[-12000:]
                    F.dump(case/"supervisor.json",row)
                    print(row["worker_log_tail"],flush=True)
                    raise RuntimeError("dual worker failed: "+str(case))
                p=case/"battle";rows=[json.loads(l) for l in (p/"decisions.jsonl").read_text().splitlines()]
                ends={s:json.loads((p/f"terminal-{s}.json").read_text()) for s in (0,1)}
                result=validate_records(rows,ends)
                for r in rows:
                    with gzip.open(p/f"graph-{r['turn']:04d}.json.gz","rb") as f:raw=f.read()
                    require(hashlib.sha256(raw).hexdigest()==r["graph_sha256"],"graph digest")
                    require(json.loads(raw)["active_action_ids"]==r["legal_ids"],"graph legality")
                    require(r["policy"]==(left,right)[r["side"]],"policy identity")
                    require(("prediction" in r)==(r["policy"]=="G002"),"prediction coverage")
                    if "prediction" in r:require(validate_prediction(raw,r["legal_ids"],r["prediction"])==r["chosen"],"recorded neural selection")
                for side,end in ends.items():
                    with gzip.open(p/f"terminal-{side}-graph.json.gz","rb") as f:raw=f.read()
                    require(hashlib.sha256(raw).hexdigest()==end["graph_sha256"],"terminal graph digest")
                    require(json.loads(raw)["active_action_ids"]==[],"terminal legal actions")
                    require(end["values"][1-end["winner"]]==0,"loser retains army value")
                saved=json.loads((p/"result.json").read_text())
                require(saved["terminal_protocol"]=="initial_connect_observation_then_first_terminal_ack","terminal protocol")
                require(saved["lifetime_protocol"]=="retain_both_envs_and_park_workers_until_process_exit","lifetime protocol")
                require(all(saved[k]==v for k,v in result.items()),"worker result mismatch")
                require(digest(slot/"Maps/gym/ml-mini.vmap")==sc["map_sha256"],"private map changed")
                neural=sum("prediction" in r for r in rows)
                require(saved["neural_decisions"]==neural and saved["model_sha256"]==(MODEL_SHA if "G002" in (left,right) else None),"neural coverage")
                row.update(result,status="PASS",initial_graph_sha256=rows[0]["graph_sha256"],neural_decisions=neural)
                require(digest(model)==MODEL_SHA,"model changed")
                F.dump(case/"supervisor.json",row);F.dump(out/"progress.json",report)
                print("CASTLE_BATTLE",i,"/8",left,right,result["winner"],result["loss_pct"],flush=True)
            report["status"]="CASTLE_NEURAL_COMPATIBILITY_COMPLETE";rc=0
        except Exception as e:
            traceback.print_exc();report.update(error=str(e),error_type=type(e).__name__)
        finally:
            report["original_data_unchanged"]=F.inventory(data)==original
            if not report["original_data_unchanged"]:report["status"]="FAILED";rc=1
            F.dump(out/"report.json",report)
            print("REPORT",out/"report.json",flush=True)
        return rc
if __name__=="__main__":raise SystemExit(main())
