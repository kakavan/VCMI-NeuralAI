#!/usr/bin/env python3
"""026F: benchmark identical battles in separate mount namespaces."""
import argparse
import concurrent.futures
import fcntl
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tarfile
import threading
import time
import traceback

LEVELS=(1,2,4,8)
SEEDS=tuple(range(271829,271853))
BASE_ARCHIVE="vcmi-026DE-026DE-WjqJVfaP.tar.gz"
BASE_SHA="40945034987048861ee029860dd5228ec01bdbe40ef26897e6e8b1425a1d98b4"
HERE=Path(__file__).resolve().parent

def require(ok,msg):
    if not ok:
        raise RuntimeError(msg)

def dump(path,obj):
    tmp=path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj,indent=2,ensure_ascii=False)+"\n")
    os.replace(tmp,path)

def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()

def inventory(path):
    # Verify original data unchanged. No symlink traversal beyond file targets.
    out={}
    for p in sorted(path.rglob("*")):
        if p.is_symlink():
            out[str(p.relative_to(path))]={"link":os.readlink(p)}
        elif p.is_file():
            out[str(p.relative_to(path))]={"size":p.stat().st_size,"sha256":digest(p)}
    return out

def baseline(root):
    p=root/"archives"/BASE_ARCHIVE
    require(digest(p)==BASE_SHA,"baseline archive hash mismatch")
    with tarfile.open(p,"r:gz") as t:
        s=json.load(t.extractfile("results/summary.json"))
    require(s["pass"] and s["all_terminal"] and s["worker_ok"]==100,"baseline not accepted")
    expected={}
    for seed in SEEDS:
        runs=[r for r in s["runs"] if r["seed"]==seed]
        require(len(runs)==2 and len({r["fingerprint"] for r in runs})==1,"baseline pair mismatch")
        expected[seed]=runs[0]["fingerprint"]
    return expected

def command(bwrap,data,slot,run,args):
    # Root is read-only; only private data, private report and private tmp are writable.
    return [bwrap,"--die-with-parent","--unshare-pid","--ro-bind","/","/",
            "--dev","/dev","--proc","/proc","--tmpfs","/tmp",
            "--bind",str(slot),str(data),"--bind",str(run),str(run),"--",*args]

def invoke(cmd,env,log,timeout=240):
    started=time.monotonic()
    with log.open("xb") as f:
        proc=subprocess.Popen(cmd,env=env,stdout=f,stderr=subprocess.STDOUT,
                              stdin=subprocess.DEVNULL,start_new_session=True)
        expired=False
        leftover=False
        try:
            proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            expired=True
        finally:
            # kill an entire group, not just wrapper. PID namespace adds cleanup.
            try:
                os.killpg(proc.pid,0)
                leftover=proc.poll() is not None
                os.killpg(proc.pid,signal.SIGKILL)
            except ProcessLookupError:
                pass
            proc.wait()
    return dict(returncode=proc.returncode,timeout=expired,leftover_group=leftover,
                elapsed=time.monotonic()-started)

def env_for(run,binpath,gym):
    e=os.environ.copy()
    for k in ("PYTHONHOME","VCMIGYM_DEBUG"):
        e.pop(k,None)
    e.update(LD_LIBRARY_PATH=str(binpath),PYTHONPATH=str(gym),PYTHONNOUSERSITE="1",
             PYTHONDONTWRITEBYTECODE="1",SDL_VIDEODRIVER="dummy",SDL_AUDIODRIVER="dummy",
             OMP_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1",MKL_NUM_THREADS="1")
    for k in ("XDG_DATA_HOME","XDG_CONFIG_HOME","XDG_CACHE_HOME"):
        p=run/k.lower()
        p.mkdir(exist_ok=True)
        e[k]=str(p)
    return e

def mem_available():
    for line in Path("/proc/meminfo").read_text().splitlines():
        if line.startswith("MemAvailable:"):
            return int(line.split()[1])
    return None

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--root",type=Path,required=True)
    a=parser.parse_args()
    root=a.root.resolve()
    lab=root/"programs/vcmi-gym026"
    gym=lab/"src"
    vc=gym/"vcmi"
    binpath=vc/"rel/bin"
    data=(binpath/"data").resolve()
    require(data==vc/"data","unexpected ML data path")
    require(Path(sys.prefix).resolve()==(lab/"venv313").resolve(),"use validated venv")
    for path,ref in ((gym,"9cdfe841ba9aa6f72a9508ec0c2eafff97efd99b"),
                     (vc,"d5b2e438f2096acf8d9a23002c5e41459c1419ad")):
        require(subprocess.check_output(["git","-C",str(path),"rev-parse","HEAD"],text=True).strip()==ref,"source pin")
    require(digest(binpath/"libmlclient.so")=="9cfc966e21b7e8dff29b4258f2fc178bb28dd8b278575cbdaa170fc30dceba93","engine changed")
    require(data.is_dir(),"missing data")
    with (lab/"026C.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        run=root/"data/gym026"/("026F-"+time.strftime("%Y%m%dT%H%M%SZ",time.gmtime())+"-"+str(os.getpid()))
        run.mkdir(parents=True,exist_ok=False)
        results=run/"results"
        results.mkdir()
        slots=run/"private-data"
        slots.mkdir()
        report={"stage":"preflight","pass":False,"levels":[],"native_shutdown_fixed":False}
        before=None
        rc=1
        os.chdir(gym)
        try:
            expected=baseline(root)
            report["baseline_sha256"]=BASE_SHA
            bwrap=shutil.which("bwrap")
            require(bwrap is not None,"bubblewrap (bwrap) not installed; no battles started")
            report["bwrap_version"]=subprocess.check_output([bwrap,"--version"],text=True).strip()
            before=inventory(data)
            dump(results/"original-before.json",before)
            # Each slot has a private copy of data. Reflink when supported.
            size=sum(x.get("size",0) for x in before.values())
            require(shutil.disk_usage(run).free>size*8+2*1024**3,"insufficient disk headroom")
            print("Preparing eight private data directories",flush=True)
            for i in range(8):
                slot=slots/f"slot-{i}"
                subprocess.run(["cp","-a","--reflink=auto",str(data),str(slot)],check=True)
            probe=results/"namespace-probe"
            probe.mkdir()
            marker=".vcmi026f-probe-"+str(os.getpid())
            require(not (data/marker).exists(),"probe collision")
            # Verify same apparent data path maps to private files, not original.
            script="from pathlib import Path; import sys; Path(sys.argv[1]).write_text(sys.argv[2])"
            for i in (0,1):
                slot=slots/f"slot-{i}"
                r=invoke(command(bwrap,data,slot,probe,[sys.executable,"-c",script,str(data/marker),str(i)]),
                         env_for(probe,binpath,gym),probe/f"probe-{i}.log",30)
                require(r["returncode"]==0 and not r["timeout"] and not r["leftover_group"],"namespace probe failed; see probe log")
                require((slot/marker).read_text()==str(i),"wrong private mount")
                require(not (data/marker).exists(),"original data modified")
            require((slots/"slot-0"/marker).read_text()=="0","slots not independent")
            for i in (0,1):
                (slots/f"slot-{i}"/marker).unlink()
            report["namespace_probe"]="PASS"
            spec=importlib.util.spec_from_file_location("batch_checker",HERE/"batch-pilot.py")
            checker=importlib.util.module_from_spec(spec)
            spec.loader.exec_module(checker)
            report["stage"]="benchmark"
            for width in LEVELS:
                stage=results/f"workers-{width}"
                stage.mkdir()
                start=time.monotonic()
                stop=threading.Event()
                records=[]
                # One thread owns one slot, so a private data directory is never used simultaneously.
                def lane(slot_id):
                    batch=[]
                    slot=slots/f"slot-{slot_id}"
                    for seed in SEEDS[slot_id::width]:
                        if stop.is_set(): break
                        case=stage/f"seed-{seed}"
                        case.mkdir()
                        row={"seed":seed,"slot":slot_id,"status":"failed"}
                        try:
                            cmd=command(bwrap,data,slot,case,[sys.executable,"-X","faulthandler","-u",str(HERE/"smoke-process.py"),
                                        "--out",str(case/"battle"),"--seed",str(seed),"--max-steps","500"])
                            row.update(invoke(cmd,env_for(case,binpath,gym),case/"process.log"))
                            require(row["returncode"]==0 and not row["timeout"] and not row["leftover_group"],"worker failure")
                            row.update(checker.check(case/"battle"))
                            require(row["seed"]==seed and row["completion"]=="terminal","wrong seed or incomplete battle")
                            require(row["fingerprint"]==expected[seed],"trace differs from sequential reference")
                            row["status"]="PASS"
                        except Exception as e:
                            row["error"]=str(e)
                            stop.set()
                        dump(case/"supervisor.json",row)
                        batch.append(row)
                        print(f"workers={width} seed={seed} {row['status']} elapsed={time.monotonic()-start:.2f}s",flush=True)
                    return batch
                mem=[]
                with concurrent.futures.ThreadPoolExecutor(max_workers=width) as pool:
                    futures=[pool.submit(lane,i) for i in range(width)]
                    pending=set(futures)
                    while pending:
                        m=mem_available()
                        if m is not None: mem.append(m)
                        _,pending=concurrent.futures.wait(pending,timeout=0.25,return_when=concurrent.futures.FIRST_COMPLETED)
                    for f in futures: records.extend(f.result())
                elapsed=time.monotonic()-start
                ok=len(records)==len(SEEDS) and all(x["status"]=="PASS" for x in records)
                stats={"workers":width,"attempted":len(records),"passed":sum(x["status"]=="PASS" for x in records),
                       "elapsed_seconds":elapsed,"battles_per_hour":len(records)*3600/elapsed if ok else None,
                       "min_system_available_ram_kib":min(mem) if mem else None,"pass":ok,"runs":sorted(records,key=lambda x:x["seed"])}
                report["levels"].append(stats)
                dump(results/"summary.json",report)
                print("LEVEL",json.dumps({k:v for k,v in stats.items() if k!="runs"}),flush=True)
                require(ok,"parallel equivalence gate failed")
            speed=report["levels"][0]["battles_per_hour"]
            for row in report["levels"]:
                row["speedup_vs_one"]=row["battles_per_hour"]/speed
                row["parallel_efficiency"]=row["speedup_vs_one"]/row["workers"]
            report["stage"]="complete"
            report["pass"]=True
            rc=0
        except BaseException as e:
            report["error"]=repr(e)
            traceback.print_exc()
        finally:
            if before is not None:
                try:
                    after=inventory(data)
                    dump(results/"original-after.json",after)
                    report["original_data_unchanged"]=before==after
                    if before!=after:
                        report["pass"]=False
                        rc=1
                except Exception as e:
                    report["inventory_error"]=repr(e)
                    report["pass"]=False
                    rc=1
            dump(results/"summary.json",report)
            # Private data copies are not included in archive or deleted automatically.
            archives=root/"archives"
            archives.mkdir(exist_ok=True)
            archive=archives/f"vcmi-{run.name}.tar.gz"
            with tarfile.open(archive,"w:gz") as t:
                t.add(results,arcname="results")
            print("SUMMARY",json.dumps({**report,"levels":[{k:v for k,v in r.items() if k!="runs"} for r in report["levels"]]}),flush=True)
            print(digest(archive),archive,flush=True)
            print("REPORT_ARCHIVE="+str(archive),flush=True)
            print("RESULT",rc,flush=True)
        return rc

if __name__=="__main__":
    sys.exit(main())
