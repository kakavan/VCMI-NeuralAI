#!/usr/bin/env python3
"""029B: test map-defined armies and single-stack layouts on isolated VCMI."""
import argparse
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
TOTAL=len(SPLITS)*len(POLICIES)*2

def publish_report(root,compact):
    repo="git@github.com:kakavan/VCMI-NeuralAI.git"
    branch="research-results"
    path="research/control/reports/029B1/"+compact["archive_sha256"]+"/report.json"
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
            git(clone,"-c","user.name=VCMI Research Controller","-c","user.email=vcmi-research@users.noreply.github.com","commit","-m","029B1: ZIP regression and controlled map T01 smoke")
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
        run=root/"data/gym026"/("029B1-"+time.strftime("%Y%m%dT%H%M%SZ",time.gmtime())+"-"+str(os.getpid()))
        results=run/"results"
        results.mkdir(parents=True,exist_ok=False)
        maps=results/"maps"
        maps.mkdir()
        slot=run/"private-data"
        report={"schema":1,"experiment":"029B1","stage":"preflight","technical_pass":False,"planned_runs":TOTAL,"seed":SEED,
                "task_commit":subprocess.check_output(["git","-C",str(HERE),"rev-parse","HEAD"],text=True).strip(),
                "base_map_sha256":BASE_SHA,"maps":[],"runs":[],"prior_failed_archive_sha256":"b3e29a9afca94fba7e63beb4ae185514de7de9b04f0272c17bf0216a140b3d4b"}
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
            for n in SPLITS:
                name=f"lesson-t01-n{n}.vmap"
                dst=maps/name
                row=make_map(source,dst,n)
                require(not (private_maps/name).exists(),"private map collision")
                shutil.copy2(dst,private_maps/name)
                require(F.digest(private_maps/name)==row["sha256"],"map copy")
                report["maps"].append(dict(row,name="gym/"+name))
            report["stage"]="battles"
            started=time.monotonic()
            for m in report["maps"]:
                n=m["split"]
                for policy in POLICIES:
                    for repeat in (1,2):
                        case=results/f"n{n}-{policy}-r{repeat}"
                        case.mkdir()
                        row={"split":n,"policy":policy,"repeat":repeat,"seed":SEED,"status":"failed"}
                        try:
                            require(F.digest(private_maps/Path(m["name"]).name)==m["sha256"],"private map changed")
                            args=[sys.executable,"-X","faulthandler","-u",str(HERE/"029B-lesson-worker.py"),
                                  "--out",str(case/"battle"),"--seed",str(SEED),"--max-steps","500","--map",m["name"],
                                  "--opponent","StupidAI","--policy",policy,"--army-target","0","--split",str(n)]
                            cmd=F.command(bwrap,data,slot,case,args)
                            row.update(L.invoke(cmd,F.env_for(case,binpath,gym),case/"process.log"))
                            require(row["returncode"]==0 and not any(row[k] for k in ("timeout","leftover_group","forced_cleanup","group_present_after_cleanup")),"worker failure")
                            row.update(A.validate(case/"battle",m["name"],"StupidAI",policy,SEED,{},0))
                            row["quantities"]=render_quantities((case/"battle/initial-render.txt").read_text())
                            require(row["quantities"]==expected_quantities(n),"runtime quantities mismatch")
                            require(row["completion"]=="terminal","nonterminal battle")
                            row["status"]="PASS"
                        except Exception as e:
                            row["error_type"]=type(e).__name__
                            # Fixed small diagnostic tail, local only. Public report retains category.
                            F.dump(case/"error.json",{"error":str(e)})
                            raise
                        finally:
                            F.dump(case/"supervisor.json",row)
                            report["runs"].append(row)
                            F.dump(results/"summary.json",report)
                            count=len(report["runs"])
                            elapsed=time.monotonic()-started
                            print(f"PROGRESS {count}/{TOTAL} n={n} {policy} r{repeat} {row['status']} ETA~{elapsed/count*(TOTAL-count):.1f}s",flush=True)
            report["stage"]="comparison"
            for n in SPLITS:
                group=[r for r in report["runs"] if r["split"]==n]
                require(len(group)==4 and len({r["initial"] for r in group})==1,"same layout initial mismatch")
                for p in POLICIES:
                    require(len({r["fingerprint"] for r in group if r["policy"]==p})==1,"repeat mismatch")
            require(len({(r["initial_own_value"],r["initial_enemy_value"]) for r in report["runs"]})==1,"initial army value mismatch")
            require(len({r["initial"] for r in report["runs"]})==4,"layout diversity mismatch")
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
                           runs=[{k:r[k] for k in ("split","policy","repeat","seed","status","returncode","timeout","leftover_group","forced_cleanup","error_type","initial","fingerprint","steps","frames","quantities","initial_own_value","initial_enemy_value","enemy_loss_pct","own_loss_pct","win","completion") if k in r} for r in report["runs"]])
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
