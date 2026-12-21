#!/usr/bin/env python3
"""029B: test map-defined armies and single-stack layouts on isolated VCMI."""
import argparse
import gzip
import hashlib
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
from lesson_maps029 import make_map, private_map_dir, render_quantities, expected_quantities, SPLITS, SEED, BASE_SHA, require
from guard_policy029 import decide, POLICIES, SEEDS, ENEMIES, TOTAL

HERE=Path(__file__).resolve().parent
def module(name,filename):
    spec=importlib.util.spec_from_file_location(name,HERE/filename)
    m=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m
F=module("parallel026","parallel-pilot.py")
L=module("lifecycle027","027A-lifecycle.py")
A=module("tactical028a","028A-tactical-pilot.py")
APPROVED=json.loads((HERE/"029D-approved-report.json").read_text())
D=module("guard029d","029D-guard-pilot.py")
from lesson_tempo029 import snapshot, examine
JOBS=[r for r in APPROVED["runs"] if not r["control"] and (r["policy"]=="retaliation_aware" or r["guard_overrides"]>0)]
TOTAL=len(JOBS)
require(TOTAL==44,"replay inventory")

def publish_report(root,compact):
    repo="git@github.com:kakavan/VCMI-NeuralAI.git"
    branch="research-results"
    path="research/control/reports/029E/"+compact["archive_sha256"]+"/report.json"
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
            git(clone,"-c","user.name=VCMI Research Controller","-c","user.email=vcmi-research@users.noreply.github.com","commit","-m","029E: observed shooter survival and retaliation opportunities")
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
        run=root/"data/gym026"/("029E-"+time.strftime("%Y%m%dT%H%M%SZ",time.gmtime())+"-"+str(os.getpid()))
        results=run/"results"
        results.mkdir(parents=True,exist_ok=False)
        maps=results/"maps"
        maps.mkdir()
        slot=run/"private-data"
        report={"schema":1,"experiment":"029E","stage":"preflight","technical_pass":False,"planned_runs":TOTAL,"seed":SEED,
                "task_commit":subprocess.check_output(["git","-C",str(HERE),"rev-parse","HEAD"],text=True).strip(),
                "base_map_sha256":BASE_SHA,"maps":[],"runs":[],"source_archive_sha256":APPROVED["archive_sha256"],"pairs":[]}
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
            with tarfile.open(archive,"r:gz") as t:
                for m in APPROVED["maps"]:
                    name=Path(m["name"]).name
                    dest=maps/name
                    dest.write_bytes(t.extractfile("results/maps/"+name).read())
                    require(F.digest(dest)==m["sha256"],"map hash")
                    require(not (private_maps/name).exists(),"map collision")
                    shutil.copy2(dest,private_maps/name)
                    require(F.digest(private_maps/name)==m["sha256"],"private map hash")
                    report["maps"].append(m)
            report["stage"]="instrumented_replay"
            started=time.monotonic()
            for ref in JOBS:
                n,enemy,seed,policy=(ref[k] for k in ("split","enemy","seed","policy"))
                m=next(x for x in report["maps"] if x["split"]==n and x["enemy"]==enemy)
                tag=f"e{enemy}-n{n}-{seed}-{policy}"
                case=results/tag
                case.mkdir()
                row={"split":n,"enemy":enemy,"seed":seed,"policy":policy,"control":False,"status":"failed"}
                try:
                    require(F.digest(private_maps/Path(m["name"]).name)==m["sha256"],"map changed")
                    require(shutil.disk_usage(run).free>4*1024**3,"disk headroom")
                    args=[sys.executable,"-X","faulthandler","-u",str(HERE/"029E-tempo-worker.py"),"--out",str(case/"battle"),
                          "--seed",str(seed),"--max-steps","500","--map",m["name"],"--opponent","StupidAI",
                          "--policy",policy,"--army-target","0","--split",str(n),"--enemy",str(enemy)]
                    cmd=F.command(bwrap,data,slot,case,args)
                    row.update(L.invoke(cmd,F.env_for(case,binpath,gym),case/"process.log"))
                    require(row["returncode"]==0 and not any(row[k] for k in ("timeout","leftover_group","forced_cleanup","group_present_after_cleanup")),"worker failure")
                    path=case/"battle"
                    row.update(D.validate(path,m["name"],policy,seed,n,enemy))
                    for k in ("fingerprint","initial","completion","steps","frames","enemy_loss_pct","own_loss_pct","win","guard_overrides"):
                        require(row[k]==ref[k],"instrumentation changed battle "+k)
                    rows=[json.loads(l) for l in (path/"trace.jsonl").read_text().splitlines()]
                    ds=rows[2:-1:2]
                    snaps=[snapshot((path/f"render-{d['step']:03d}.txt").read_text()) for d in ds]
                    row.update(examine(ds,snaps))
                    F.dump(path/"slot-observations.json",[
                        dict(s,step=d["step"],state_sha256=d["sha256"],chosen=d["chosen"],chosen_type=d["action_types"][str(d["chosen"])])
                        for d,s in zip(ds,snaps)])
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
                    print(f"PROGRESS {count}/{TOTAL} {tag} {row['status']} ETA~{elapsed/count*(TOTAL-count):.1f}s",flush=True)
            require(len(report["runs"])==TOTAL and all(r["status"]=="PASS" for r in report["runs"]),"replay count")
            for p in APPROVED["pairs"]:
                if not p["overrides"]:continue
                g=[r for r in report["runs"] if all(r[k]==p[k] for k in ("split","enemy","seed"))]
                require(len(g)==2,"pair inventory")
                x=next(r for r in g if r["policy"]=="retaliation_aware")
                y=next(r for r in g if r["policy"]=="guard_approach")
                report["pairs"].append(dict(p,shoot_action_diff=y["shooter_actions"]-x["shooter_actions"],
                    shooter_absent_step_base=x["first_observed_shooter_absent_step"],
                    shooter_absent_step_guard=y["first_observed_shooter_absent_step"]))
            require(len(report["pairs"])==12,"changed pair count")
            report["retaliation_opportunity_count"]=sum(r["retaliation_opportunity_count"] for r in report["runs"])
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
                           runs=[{k:r[k] for k in ("split","enemy","policy","seed","control","guard_eligible","guard_overrides","proxy_distance_gain","status","returncode","timeout","leftover_group","forced_cleanup","error_type","initial","fingerprint","steps","frames","quantities","initial_own_value","initial_enemy_value","enemy_loss_pct","own_loss_pct","win","completion","shooter_actions","shoot_steps","first_observed_shooter_absent_step","shooter_quantity_before_last_decision","retaliation_opportunity_count","retaliation_opportunities") if k in r} for r in report["runs"]])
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
