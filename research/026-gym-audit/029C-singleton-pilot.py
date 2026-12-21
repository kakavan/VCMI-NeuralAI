#!/usr/bin/env python3
"""029B: test map-defined armies and single-stack layouts on isolated VCMI."""
import argparse
import concurrent.futures
import gzip
import hashlib
import statistics
import fcntl
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import traceback
from lesson_maps029 import make_map, private_map_dir, render_quantities, expected_quantities, SPLITS, POLICIES, SEED, BASE_SHA, require

HERE=Path(__file__).resolve().parent
def module(name,filename):
    spec=importlib.util.spec_from_file_location(name,HERE/filename)
    m=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m
F=module("parallel026","parallel-pilot.py")
L=module("lifecycle027","027A-lifecycle.py")
A=module("tactical028a","028A-tactical-pilot.py")
from lesson_roots029 import active_quantity, select_root, CONTINUATION, CONT_POLICIES, LAYOUTS, MAX_TOTAL
APPROVED=json.loads((HERE/"029B1-approved-report.json").read_text())
V=module("confirm028","028C-confirm-pilot.py")

def publish_report(root,compact):
    repo="git@github.com:kakavan/VCMI-NeuralAI.git"
    branch="research-results"
    path="research/control/reports/029C/"+compact["archive_sha256"]+"/report.json"
    payload=json.dumps(compact,sort_keys=True,indent=2,allow_nan=False)+"\n"
    def git(cwd,*args):
        return subprocess.check_output(["git","-C",str(cwd),*args],text=True,timeout=180).strip()
    with tempfile.TemporaryDirectory(prefix="029B-publish-",dir=root/"data") as d:
        clone=Path(d)/"repo"
        subprocess.run(["git","clone","--single-branch","--branch",branch,repo,str(clone)],check=True,timeout=180)
        require(git(clone,"branch","--show-current")==branch,"publication branch mismatch")
        dst=clone/path
        if dst.exists():
            require(dst.read_text()==payload,"immutable report conflict")
        else:
            dst.parent.mkdir(parents=True,exist_ok=True)
            dst.write_text(payload)
            git(clone,"add","--",path)
            require(git(clone,"diff","--cached","--name-only")==path,"unexpected staged paths")
            git(clone,"-c","user.name=VCMI Research Controller","-c","user.email=vcmi-research@users.noreply.github.com","commit","-m","029C: singleton root-action comparisons")
            git(clone,"push","origin","HEAD:refs/heads/"+branch)
        git(clone,"fetch","origin",branch)
        require(git(clone,"show","FETCH_HEAD:"+path)==payload.strip(),"remote readback mismatch")
        print("PUBLISHED_COMMIT="+git(clone,"rev-parse","FETCH_HEAD"),flush=True)
        print("REPORT_PATH="+path,flush=True)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--root",type=Path,required=True)
    p.add_argument("--publish",action="store_true")
    a=p.parse_args()
    root=a.root.resolve()
    lab=root/"programs/vcmi-gym026"
    gym=lab/"src"
    vc=gym/"vcmi"
    binpath=vc/"rel/bin"
    data=(binpath/"data").resolve()
    require(data==vc/"data","unexpected ML data path")
    require(Path(sys.prefix).resolve()==(lab/"venv313").resolve(),"use validated engine venv")
    for path,ref in ((gym,"9cdfe841ba9aa6f72a9508ec0c2eafff97efd99b"),(vc,"d5b2e438f2096acf8d9a23002c5e41459c1419ad")):
        require(subprocess.check_output(["git","-C",str(path),"rev-parse","HEAD"],text=True).strip()==ref,"source pin")
    require(F.digest(binpath/"libmlclient.so")=="9cfc966e21b7e8dff29b4258f2fc178bb28dd8b278575cbdaa170fc30dceba93","engine changed")
    source=gym/"maps/gym/ml-mini.vmap"
    require(F.digest(source)==BASE_SHA,"base map pin")
    with (lab/"026C.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        run=root/"data/gym026"/("029C-"+time.strftime("%Y%m%dT%H%M%SZ",time.gmtime())+"-"+str(os.getpid()))
        results=run/"results"
        results.mkdir(parents=True,exist_ok=False)
        maps=results/"maps"
        maps.mkdir()
        slot=run/"private-data"
        report={"schema":1,"experiment":"029C","stage":"preflight","technical_pass":False,"max_planned_runs":MAX_TOTAL,"seed":SEED,
                "task_commit":subprocess.check_output(["git","-C",str(HERE),"rev-parse","HEAD"],text=True).strip(),
                "base_map_sha256":BASE_SHA,"maps":[],"runs":[],"source_archive_sha256":APPROVED["archive_sha256"],"states":[],"excluded":[]}
        before=None
        rc=1
        os.chdir(gym)
        try:
            bwrap=shutil.which("bwrap")
            require(bwrap is not None,"bubblewrap missing")
            before=F.inventory(data)
            F.dump(results/"original-before.json",before)
            require(shutil.disk_usage(run).free>sum(x.get("size",0) for x in before.values())+4*1024**3,"disk headroom")
            subprocess.run(["cp","-a","--reflink=auto",str(data),str(slot)],check=True)
            private_maps=private_map_dir(slot)
            probe=results/"namespace-probe"
            probe.mkdir()
            marker=".vcmi029b-probe-"+str(os.getpid())
            require(not (data/marker).exists(),"marker collision")
            cmd=F.command(bwrap,data,slot,probe,[sys.executable,"-c","from pathlib import Path; import sys; Path(sys.argv[1]).write_text('private')",str(data/marker)])
            status=L.invoke(cmd,F.env_for(probe,binpath,gym),probe/"process.log",30)
            require(status["returncode"]==0 and not any(status[k] for k in ("timeout","leftover_group","forced_cleanup","group_present_after_cleanup")),"namespace probe failure")
            require(not (data/marker).exists() and (slot/marker).read_text()=="private","namespace mismatch")
            (slot/marker).unlink()
            report["stage"]="maps"
            archive=root/"archives"/APPROVED["archive_name"]
            require(F.digest(archive)==APPROVED["archive_sha256"],"source archive SHA")
            refs={}
            with tarfile.open(archive,"r:gz") as t:
                for n in LAYOUTS:
                    m=next(x for x in APPROVED["maps"] if x["split"]==n)
                    name=Path(m["name"]).name
                    dest=maps/name
                    dest.write_bytes(t.extractfile("results/maps/"+name).read())
                    require(F.digest(dest)==m["sha256"],"map hash")
                    shutil.copy2(dest,private_maps/name)
                    require(F.digest(private_maps/name)==m["sha256"],"private map hash")
                    report["maps"].append(m)
                    ref=next(x for x in APPROVED["runs"] if x["split"]==n and x["policy"]=="attack_first" and x["repeat"]==1)
                    refs[n]=ref
            # One private slot for survey and root tests; no engine rebuild.
            # Sequential execution is intentional for the first active-marker check.
            started=time.monotonic()
            def run_job(n,tag,args_extra,validator,extra):
                case=results/tag
                case.mkdir()
                m=next(x for x in report["maps"] if x["split"]==n)
                row={"split":n,"status":"failed","job":tag,**extra}
                try:
                    require(F.digest(private_maps/Path(m["name"]).name)==m["sha256"],"map changed")
                    require(shutil.disk_usage(run).free>4*1024**3,"disk headroom")
                    args=[sys.executable,"-X","faulthandler","-u",str(HERE/"029C-singleton-worker.py"),
                          "--out",str(case/"battle"),"--seed",str(SEED),"--max-steps","500","--map",m["name"],
                          "--opponent","StupidAI","--policy","attack_first","--army-target","0","--split",str(n)]+args_extra
                    cmd=F.command(bwrap,data,slot,case,args)
                    row.update(L.invoke(cmd,F.env_for(case,binpath,gym),case/"process.log"))
                    require(row["returncode"]==0 and not any(row[k] for k in ("timeout","leftover_group","forced_cleanup","group_present_after_cleanup")),"worker failure")
                    row.update(validator(case/"battle"))
                    row["status"]="PASS"
                except Exception as e:
                    row["error_type"]=type(e).__name__
                    F.dump(case/"error.json",{"error":str(e)})
                    raise
                finally:
                    F.dump(case/"supervisor.json",row)
                    report["runs"].append(row)
                    F.dump(results/"summary.json",report)
                    count=len(report["runs"])
                    elapsed=time.monotonic()-started
                    planned=report.get("planned_runs",MAX_TOTAL)
                    print(f"PROGRESS {count}/{planned} {tag} {row['status']} ETA~{elapsed/count*max(0,planned-count):.1f}s",flush=True)
                return case/"battle",row

            report["stage"]="survey"
            selected=[]
            for n in LAYOUTS:
                m=next(x for x in report["maps"] if x["split"]==n)
                def validate_survey(path):
                    row=A.validate(path,m["name"],"StupidAI","attack_first",SEED,{},0)
                    require(row["completion"]=="terminal" and row["fingerprint"]==refs[n]["fingerprint"],"survey control changed")
                    require(render_quantities((path/"initial-render.txt").read_text())==expected_quantities(n),"initial quantity")
                    return row
                path,row=run_job(n,f"survey-n{n}",["--survey"],validate_survey,{"control":True})
                rows=[json.loads(l) for l in (path/"trace.jsonl").read_text().splitlines()]
                ds=rows[2:-1:2]
                quantities=[active_quantity((path/f"render-{d['step']:03d}.txt").read_text()) for d in ds]
                F.dump(path/"survey.json",[{"step":d["step"],"hash":d["sha256"],"quantity":q,"legal_count":len(d["legal_ids"]),"types":sorted(set(d["action_types"].values()))} for d,q in zip(ds,quantities)])
                d=select_root(ds,quantities)
                if d is None:
                    report["excluded"].append({"split":n,"reason":"no_eligible_single_creature_root","single_creature_decisions":quantities.count(1)})
                    continue
                spec={"id":f"T01-n{n}","split":n,"seed":SEED,"step":d["step"],"hash":d["sha256"],"fingerprint":row["fingerprint"],"legal_actions":len(d["legal_ids"]),"active_quantity":1}
                selected.append((spec,path,rows,d))
            require(bool(selected),"no eligible singleton positions")
            report["planned_runs"]=len(LAYOUTS)+sum(s["legal_actions"] for s,_,_,_ in selected)*len(CONTINUATION)*len(CONT_POLICIES)
            require(report["planned_runs"]<=MAX_TOTAL,"budget")
            report["stage"]="branches"
            for spec,path,rows,d in selected:
                n=spec["split"]
                records=[]
                for action in d["legal_ids"]:
                    for policy in CONT_POLICIES:
                        for seed in CONTINUATION:
                            def validate_branch(battle):
                                row=V.verify(battle,spec,rows,action,seed,policy,False)
                                require(active_quantity((battle/f"render-{spec['step']:03d}.txt").read_text())==1,"root quantity mismatch")
                                return row
                            args=["--reference",str(path/"trace.jsonl"),"--branch-step",str(spec["step"]),
                                  "--force-action",str(action),"--continuation-seed",str(seed),"--continuation-policy",policy]
                            _,row=run_job(n,f"n{n}-a{action}-{policy}-s{seed}",args,validate_branch,
                                          {"control":False,"action":action,"continuation_policy":policy,"continuation_seed":seed})
                            records.append(row)
                actions=[]
                for action in d["legal_ids"]:
                    by_policy={}
                    for policy in CONT_POLICIES:
                        group=[r for r in records if r["action"]==action and r["continuation_policy"]==policy]
                        require(len(group)==len(CONTINUATION) and {r["continuation_seed"] for r in group}==set(CONTINUATION),"rollout coverage")
                        terminal=[r for r in group if r["completion"]=="terminal"]
                        complete=len(terminal)==len(CONTINUATION)
                        by_policy[policy]={"complete":complete,"terminal":len(terminal),
                            "enemy_mean_pct":statistics.mean(r["enemy_loss_pct"] for r in terminal) if complete else None,
                            "own_mean_pct":statistics.mean(r["own_loss_pct"] for r in terminal) if complete else None,
                            "wins":sum(r["win"] is True for r in terminal),
                            "outcomes":[{k:r[k] for k in ("continuation_seed","completion","enemy_loss_pct","own_loss_pct","win","fingerprint")} for r in group]}
                    actions.append({"action":action,"type":d["action_types"][str(action)],"by_policy":by_policy})
                state=dict(spec,baseline_action=d["chosen"],actions=actions,complete=all(z["complete"] for a in actions for z in a["by_policy"].values()))
                with gzip.open(path/"observations.jsonl.gz","rb") as f:
                    for _ in range(spec["step"]): payload=f.readline()
                require(hashlib.sha256(payload[:-1]).hexdigest()==spec["hash"],"root graph hash")
                state_dir=results/spec["id"]
                state_dir.mkdir()
                (state_dir/"graph.json").write_bytes(payload[:-1])
                F.dump(state_dir/"labels.json",state)
                report["states"].append(state)
                F.dump(results/"summary.json",report)
            require(len(report["runs"])==report["planned_runs"],"run count")
            report["terminal_runs"]=sum(r["completion"]=="terminal" for r in report["runs"])
            report["decisions"]=sum(r["steps"] for r in report["runs"])
            report["frames"]=sum(r["frames"] for r in report["runs"])
            report["stage"]="complete"
            report["technical_pass"]=True
            rc=0
        except Exception as e:
            report["error_type"]=type(e).__name__
            report["local_error"]=str(e)
            traceback.print_exc()
        finally:
            if before is not None:
                after=F.inventory(data)
                F.dump(results/"original-after.json",after)
                report["original_data_unchanged"]=after==before
            else:
                report["original_data_unchanged"]=None
            report["base_map_unchanged"]=F.digest(source)==BASE_SHA
            if report["original_data_unchanged"] is not True or not report["base_map_unchanged"]:
                report["technical_pass"]=False
                rc=1
            F.dump(results/"summary.json",report)
            target=root/"archives"/f"vcmi-{run.name}.tar.gz"
            with tarfile.open(target,"w:gz") as t:
                t.add(results,arcname="results")
            compact={k:v for k,v in report.items() if k not in ("local_error","runs")}
            compact.update(archive_name=target.name,archive_sha256=F.digest(target),attempted=len(report["runs"]),
                           passed=sum(r["status"]=="PASS" for r in report["runs"]),
                           runs=[{k:r[k] for k in ("split","control","action","continuation_policy","continuation_seed","job","status","returncode","timeout","leftover_group","forced_cleanup","error_type","initial","fingerprint","steps","frames","quantities","initial_own_value","initial_enemy_value","enemy_loss_pct","own_loss_pct","win","completion") if k in r} for r in report["runs"]])
            F.dump(root/"archives"/(target.name+".compact.json"),compact)
            print("REPORT_ARCHIVE="+str(target),flush=True)
            print("COMPACT_REPORT="+str(target)+".compact.json",flush=True)
            if a.publish:
                try: publish_report(root,compact)
                except Exception:
                    traceback.print_exc()
                    print("PUBLICATION_FAILED",flush=True)
                    if rc==0: rc=2
            print("RESULT",rc,flush=True)
        return rc
if __name__=="__main__":
    sys.exit(main())
