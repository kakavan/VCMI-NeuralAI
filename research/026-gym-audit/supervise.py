#!/usr/bin/env python3
"""026C1: supervisor verifies persisted trace and actual isolated-process status."""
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
    require(result["status"]=="terminal","non-terminal battle")
    prev=rows[1]["sha256"]
    require(prev==result["initial_sha256"],"initial hash")
    reward=0
    for i in range(n):
        d,t=rows[2+i*2:4+i*2]
        require(d["event"]=="decision" and t["event"]=="transition","event order")
        require(d["step"]==t["step"]==i+1,"step order")
        require(d["sha256"]==prev,"broken state chain")
        ids=d["legal_ids"]
        require(ids and len(ids)==len(set(ids)) and d["chosen"] in ids,"invalid choice")
        require(set(d["action_types"])=={str(x) for x in ids},"type coverage")
        require(set(d["action_types"].values())<={0,1,2,3,4},"unknown action type")
        require(not t["truncated"] and t["terminated"]==(i==n-1),"terminal flags")
        require(math.isfinite(t["reward"]),"non-finite reward")
        reward+=t["reward"]
        prev=t["sha256"]
    require(prev==result["final_sha256"],"final hash")
    require(math.isclose(reward,result["reward"],rel_tol=1e-10,abs_tol=1e-8),"reward sum")
    # Keep every field except runtime and intentionally different exit strategy.
    stable=[dict(row) for row in rows]
    stable[-1].pop("wall_seconds",None)
    stable[-1].pop("exit_strategy",None)
    fingerprint=hashlib.sha256(json.dumps(stable,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    return dict(steps=n,initial=result["initial_sha256"],final=result["final_sha256"],fingerprint=fingerprint,reward=result["reward"],wall_seconds=result["wall_seconds"],win=result["info"]["is_success"])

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
        summary.update(check(path/"battle"))
        result=json.loads((path/"battle"/"result.json").read_text())
        require(result.get("exit_strategy")=="process_boundary","missing strategy")
        require(proc.returncode==0 and not timed_out and not leftover,"process failure")
        summary["status"]="terminal_worker_exit_ok"
    except Exception as e:
        summary["status"]="failed"
        summary["error"]=str(e)
    print(json.dumps(summary,ensure_ascii=False),flush=True)
    (path/"supervisor.json").write_text(json.dumps(summary,indent=2)+"\n")
    return summary

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--previous",type=Path,required=True)
    a=p.parse_args()
    root=a.out.resolve()
    root.mkdir(exist_ok=False,parents=True)
    report={}
    try:
        report["original_trace"]=check(a.previous.resolve())
        report["original_process_exit"]=139
    except Exception as e:
        report["original_trace_error"]=str(e)
    worker=Path(__file__).with_name("smoke-process.py").resolve()
    results=[]
    for i in range(1,4):
        r=run(worker,root,i,271828)
        results.append(r)
        if r["status"]!="terminal_worker_exit_ok": break
    report["runs"]=results
    ok=len(results)==3 and all(r["status"]=="terminal_worker_exit_ok" for r in results)
    report["worker_pass"]=ok
    report["repeat_observation_trace_equal"]=ok and len({r["fingerprint"] for r in results})==1
    old=report.get("original_trace")
    report["matches_original_trace"]=bool(ok and old and all(r["fingerprint"]==old["fingerprint"] for r in results))
    report["native_shutdown_fixed"]=False
    (root/"summary.json").write_text(json.dumps(report,indent=2)+"\n")
    print("SUMMARY",json.dumps(report,ensure_ascii=False),flush=True)
    return 0 if ok else 1

if __name__=="__main__":
    sys.exit(main())
