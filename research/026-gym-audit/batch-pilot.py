#!/usr/bin/env python3
"""026DE: paired sequential trials of the validated one-battle worker."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

def require(ok, msg):
    if not ok:
        raise ValueError(msg)

def check(path):
    result=json.loads((path/"result.json").read_text())
    rows=[json.loads(line) for line in (path/"trace.jsonl").read_text().splitlines()]
    n=result["steps"]
    require(type(n) is int and 0<n<=500,"invalid step count")
    require(len(rows)==3+2*n,"trace length")
    require(rows[0]["event"]=="start" and rows[1]["event"]=="initial" and rows[-1]["event"]=="result","trace boundaries")
    require(result["seed"]==rows[0]["seed"],"seed")
    require(result=={k:v for k,v in rows[-1].items() if k!="event"},"result mismatch")
    completion=result["status"]
    require(completion in {"terminal","engine_truncated","external_step_limit"},"unknown completion")
    prev=rows[1]["sha256"]
    require(prev==result["initial_sha256"],"initial hash")
    reward=0
    chosen_counts={str(k):0 for k in range(5)}
    legal_count=0
    for i in range(n):
        d,t=rows[2+i*2:4+i*2]
        require(d["event"]=="decision" and t["event"]=="transition","event order")
        require(d["step"]==t["step"]==i+1,"step order")
        require(d["sha256"]==prev,"broken state chain")
        ids=d["legal_ids"]
        require(ids and len(ids)==len(set(ids)) and d["chosen"] in ids,"invalid choice")
        require(set(d["action_types"])=={str(x) for x in ids},"type coverage")
        require(set(d["action_types"].values())<={0,1,2,3,4},"unknown action type")
        require(type(t["terminated"]) is bool and type(t["truncated"]) is bool,"flag types")
        if i<n-1:
            require(not t["terminated"] and not t["truncated"],"early completion")
        elif completion=="terminal":
            require(t["terminated"] and not t["truncated"],"terminal flags")
        elif completion=="engine_truncated":
            require(t["truncated"],"truncation flags")
        else:
            require(not t["terminated"] and not t["truncated"] and n==500,"external limit flags")
        require(math.isfinite(t["reward"]),"non-finite reward")
        reward+=t["reward"]
        legal_count+=len(ids)
        chosen_counts[str(d["action_types"][str(d["chosen"])])]+=1
        prev=t["sha256"]
    require(prev==result["final_sha256"],"final hash")
    require(math.isclose(reward,result["reward"],rel_tol=1e-10,abs_tol=1e-8),"reward sum")
    stable=[dict(row) for row in rows]
    stable[-1].pop("wall_seconds",None)
    stable[-1].pop("exit_strategy",None)
    fingerprint=hashlib.sha256(json.dumps(stable,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    win=result["info"]["is_success"] if completion=="terminal" else None
    return dict(seed=result["seed"],completion=completion,steps=n,initial=result["initial_sha256"],final=result["final_sha256"],fingerprint=fingerprint,reward=result["reward"],wall_seconds=result["wall_seconds"],win=win,legal_count=legal_count,chosen_counts=chosen_counts)

def group_exists(pid):
    try:
        os.killpg(pid,0)
        return True
    except ProcessLookupError:
        return False

def run(worker,root,i,seed):
    path=root/f"run-{i:02}"
    path.mkdir()
    env=os.environ.copy()
    for key in ("XDG_DATA_HOME","XDG_CONFIG_HOME","XDG_CACHE_HOME"):
        p=path/key.lower()
        p.mkdir()
        env[key]=str(p)
    started=time.monotonic()
    with (path/"process.log").open("xb") as log:
        proc=subprocess.Popen([sys.executable,"-X","faulthandler","-u",str(worker),"--out",str(path/"battle"),"--seed",str(seed),"--max-steps","500"],env=env,stdout=log,stderr=subprocess.STDOUT,start_new_session=True,stdin=subprocess.DEVNULL)
        timed_out=False
        try:
            proc.wait(timeout=240)
        except subprocess.TimeoutExpired:
            timed_out=True
            try: os.killpg(proc.pid,signal.SIGKILL)
            except ProcessLookupError: pass
            proc.wait()
        finally:
            # Do not silently leave any descendant process running.
            leftover=group_exists(proc.pid)
            if leftover:
                try: os.killpg(proc.pid,signal.SIGKILL)
                except ProcessLookupError: pass
            if proc.poll() is None: proc.wait()
    summary=dict(run=i,seed=seed,returncode=proc.returncode,timeout=timed_out,leftover_group=leftover,elapsed=time.monotonic()-started)
    try:
        verified=check(path/"battle")
        require(verified["seed"]==seed,"requested seed mismatch")
        summary.update(verified)
        result=json.loads((path/"battle"/"result.json").read_text())
        require(result.get("exit_strategy")=="process_boundary","missing strategy")
        require(proc.returncode==0 and not timed_out and not leftover,"process failure")
        summary["status"]="worker_exit_ok"
    except Exception as e:
        summary["status"]="failed"
        summary["error"]=str(e)
    print(json.dumps(summary,ensure_ascii=False),flush=True)
    (path/"supervisor.json").write_text(json.dumps(summary,indent=2)+"\n")
    return summary

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--control",type=Path,required=True)
    a=p.parse_args()
    root=a.out.resolve()
    root.mkdir(exist_ok=False,parents=True)
    report={"plan":"50 distinct seeds, two sequential passes, 100 total; no parallelism","native_shutdown_fixed":False}
    runs=[]
    started=time.monotonic()
    def save():
        good=[r for r in runs if r["status"]=="worker_exit_ok"]
        groups={}
        for r in good:
            groups.setdefault(r["seed"],[]).append(r)
        pairs=[(seed,x) for seed,x in sorted(groups.items()) if len(x)==2]
        mismatch=[seed for seed,x in pairs if x[0]["fingerprint"]!=x[1]["fingerprint"]]
        counts={k:sum(r["completion"]==k for r in good) for k in ("terminal","engine_truncated","external_step_limit")}
        report.update(attempted=len(runs),worker_ok=len(good),failed=len(runs)-len(good),
                      completion_counts=counts,verified_pairs=len(pairs),mismatched_seeds=mismatch,
                      distinct_initial_hashes=len({r["initial"] for r in good}),
                      distinct_final_hashes=len({r["final"] for r in good}),
                      decisions=sum(r["steps"] for r in good),
                      legal_count=sum(r["legal_count"] for r in good),
                      chosen_counts={str(k):sum(r["chosen_counts"][str(k)] for r in good) for k in range(5)},
                      terminal_wins=sum(r["win"] is True for r in good),
                      elapsed=time.monotonic()-started,runs=runs)
        report["pass"]=len(good)==100 and len(pairs)==50 and not mismatch
        report["all_terminal"]=counts["terminal"]==100
        tmp=root/"summary.tmp"
        tmp.write_text(json.dumps(report,indent=2)+"\n")
        os.replace(tmp,root/"summary.json")
    try:
        # Revalidate a known trace with the expanded checker before launching.
        control=check(a.control.resolve())
        require(control["fingerprint"]=="a23ac9afc717b4423f4fff19d716cb54a1e31cf801bbc70b312ccc30b53d01cd","control fingerprint")
        report["control"]=control
        worker=Path(__file__).with_name("smoke-process.py").resolve()
        seeds=list(range(271829,271879))
        for i,seed in enumerate(seeds+seeds,1):
            r=run(worker,root,i,seed)
            runs.append(r)
            save()
            elapsed=time.monotonic()-started
            print(f"PROGRESS {i}/100 elapsed={elapsed:.1f}s ETA~{elapsed/i*(100-i):.1f}s",flush=True)
            if r["status"]!="worker_exit_ok":
                report["stop_reason"]="worker or trace failure"
                break
    except BaseException as e:
        report["stop_reason"]=repr(e)
        raise
    finally:
        save()
        print("SUMMARY",json.dumps({k:v for k,v in report.items() if k!="runs"},ensure_ascii=False),flush=True)
    return 0 if report["pass"] else 1

if __name__=="__main__":
    sys.exit(main())
