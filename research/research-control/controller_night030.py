#!/usr/bin/env python3
"""RC001 r1: manual evidence audit, one Qwen classification, explicit publication."""
import argparse
import contextlib
import fcntl
import gzip
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import tarfile
import tempfile
import time
import urllib.request

HERE=Path(__file__).resolve().parent
REPO="git@github.com:kakavan/VCMI-NeuralAI.git"
BRANCH="research-results"
TASK_PATH="research/control/tasks/RC001/1.json"
REPORT_PATH="research/control/reports/RC001/1/report.json"
API="http://127.0.0.1:8089"
ALIAS="qwen4-ces"
APPROVED={"schema":1,"id":"RC001","revision":1,"command":"START","operation":"audit_027C31","archive":"vcmi-027C31-20261221T163432Z-1039613.tar.gz","archive_sha256":"ce8719c4e50dda992b5bf2f874ec7399652f870697fa9e5e5d36040ea8bcdafd","max_model_calls":1,"max_new_battles":0,"expected_runs":20}
CATEGORIES={"technical":"PASS","repeatability":"FAIL","causal_status":"NOT_PROVED"}
PRIORITIES={"reproducible_tactics","battleai_rng_research","data_integrity"}
ACTIONS={"continue_stupidai","defer_battleai_comparison","request_independent_audit"}
OPENER=urllib.request.build_opener(urllib.request.ProxyHandler({}))

def require(ok,msg):
    if not ok:
        raise ValueError(msg)

def git(cwd,*args):
    return subprocess.check_output(["git","-C",str(cwd),*args],text=True,timeout=120).strip()

def digest(path):
    with path.open("rb") as f: return hashlib.file_digest(f,"sha256").hexdigest()

def canonical(obj):
    return (json.dumps(obj,sort_keys=True,ensure_ascii=False,indent=2,allow_nan=False)+"\n").encode()

def save(path,obj):
    tmp=path.with_suffix(".tmp")
    tmp.write_bytes(canonical(obj))
    os.replace(tmp,path)

def validate_task(t):
    require(type(t) is dict and t==APPROVED and all(type(t[k]) is type(v) for k,v in APPROVED.items()),"unapproved task or budget")
    return t

def read_member(t,name,limit):
    m=t.getmember(name)
    require(m.isfile() and m.size<=limit,"invalid archive member "+name)
    with t.extractfile(m) as f: return f.read()

def audit(path,task):
    require(digest(path)==task["archive_sha256"],"archive SHA256 mismatch")
    spec=importlib.util.spec_from_file_location("checker",HERE.parent/"026-gym-audit/batch-pilot.py")
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    with tarfile.open(path,"r:gz") as t:
        require(len(t.getnames())==len(set(t.getnames())),"duplicate member")
        s=json.loads(read_member(t,"results/summary.json",4*1024**2))
        require(s["pass"] and s["all_terminal"] and s["original_data_unchanged"],"archive gate")
        entries=s["controls"]+[r for g in s["scenarios"] for r in g["runs"]]
        require(len(entries)==20,"case count")
        for i,r in enumerate(entries,1):
            require(r["scenario"] in {"legacy-controls","width-1-StupidAI","width-1-BattleAI"} and r["policy"] in {"legacy","uniform","attack_first"} and type(r["seed"]) is int and type(r["repeat"]) is int,"case metadata")
            base=f"results/{r['scenario']}/rep-{r['repeat']}-{r['policy']}-{r['seed']}"
            require(json.loads(read_member(t,base+"/supervisor.json",1024**2))==r,"supervisor mismatch")
            require(r["status"]=="PASS" and r["returncode"]==0 and not any(r[k] for k in ("timeout","leftover_group","forced_cleanup","group_present_after_cleanup")),"process failure")
            with tempfile.TemporaryDirectory() as d:
                p=Path(d)
                for n in ("trace.jsonl","result.json"):
                    (p/n).write_bytes(read_member(t,base+"/battle/"+n,16*1024**2))
                v=mod.check(p)
                rows=[json.loads(line) for line in (p/"trace.jsonl").read_text().splitlines()]
            for k in ("seed","completion","steps","initial","final","fingerprint","reward","win","legal_count","chosen_counts"):
                require(v[k]==r[k],"trace mismatch "+k)
            require(v["completion"]=="terminal","nonterminal")
            require(rows[0]["opponent"]==r["opponent"] and rows[0]["policy"]==("uniform_active_action" if r["policy"]=="legacy" else r["policy"]),"trace metadata")
            expected=[rows[1]["sha256"]]+[x["sha256"] for x in rows[3:-1:2]]
            m=t.getmember(base+"/battle/observations.jsonl.gz")
            require(m.isfile() and m.size<=128*1024**2,"observation size")
            with t.extractfile(m) as src,gzip.GzipFile(fileobj=src) as f:
                for j,h in enumerate(expected):
                    line=f.readline(8*1024**2)
                    require(line.endswith(b"\n") and hashlib.sha256(line[:-1]).hexdigest()==h,"observation hash")
                    if j<v["steps"]:
                        require(json.loads(line)["active_action_ids"]==rows[2+j*2]["legal_ids"],"legal list mismatch")
                require(not f.read(1),"extra frame")
            require(len(expected)==r["frames"],"frame count")
            print(f"AUDIT {i}/20",flush=True)
        require(len({(r["scenario"],r["seed"],r["repeat"],r["policy"]) for r in entries})==20,"duplicate case")
        before=json.loads(read_member(t,"results/original-before.json",4*1024**2))
        after=json.loads(read_member(t,"results/original-after.json",4*1024**2))
        require(before==after,"original data changed")
        groups={}
        for opponent in ("StupidAI","BattleAI"):
            g=[r for r in entries if r["policy"]!="legacy" and r["opponent"]==opponent]
            require(len(g)==6 and all(r["seed"]==272006 for r in g),"diagnostic group")
            groups[opponent]={"runs":len(g),"initial_variants":len({r["initial"] for r in g}),
                              "trace_variants":{p:len({r["fingerprint"] for r in g if r["policy"]==p}) for p in ("uniform","attack_first")}}
        require(sum(r["policy"]=="legacy" for r in entries)==8,"control count")
        facts={"runs":20,"terminal":20,"decisions":sum(r["steps"] for r in entries),
               "legal_id_entries":sum(r["legal_count"] for r in entries),"frames":sum(r["frames"] for r in entries),
               "native_rng_trace_runs":sum(r.get("rng_logging_observed",False) for r in entries),
               "groups":groups,"original_data_unchanged":True,"causal_intervention_performed":False}
        require(facts["decisions"]==s["total_decisions"] and facts["frames"]==s["total_frames"] and facts["native_rng_trace_runs"]==s["rng_trace_runs"],"aggregate mismatch")
        require(groups["StupidAI"]["initial_variants"]==1 and groups["BattleAI"]["initial_variants"]>1,"unexpected repeatability status")
        return facts

def request(path,obj=None,timeout=10):
    data=None if obj is None else json.dumps(obj).encode()
    req=urllib.request.Request(API+path,data=data,headers={"Content-Type":"application/json"})
    with OPENER.open(req,timeout=timeout) as r: return json.load(r)

def ready():
    try:
        return request("/health").get("status")=="ok" and ALIAS in [x["id"] for x in request("/v1/models")["data"]]
    except Exception: return False

@contextlib.contextmanager
def model(root,mode,local):
    if mode=="reuse":
        require(ready(),"existing endpoint unavailable or wrong alias")
        yield
        return
    require(subprocess.run(["pgrep","-x","llama-server"],stdout=subprocess.DEVNULL).returncode==1,"llama-server already running; explicit reuse only")
    with socket.socket() as sock:
        require(sock.connect_ex(("127.0.0.1",8089))!=0,"port occupied")
    binary=Path.home()/"Projects/LocalAIResearch/llama.cpp/build-cpu/bin/llama-server"
    weights=root.parent/"LocalAIResearch/models/Qwen4-35B-A3B"
    first=weights/"Qwen4-35B-A3B-UD-Q4_K_M-00001-of-00002.gguf"
    second=weights/"Qwen4-35B-A3B-UD-Q4_K_M-00002-of-00002.gguf"
    require(binary.is_file() and first.is_file() and second.is_file(),"existing Qwen installation not found")
    with (local/"llama-server.log").open("ab") as log:
        proc=subprocess.Popen(["nice","-n","10",str(binary),"-m",str(first),"-ngl","0","-t","12","-tb","16","-c","32768","-np","1","--no-context-shift","--jinja","--host","127.0.0.1","--port","8089","--alias",ALIAS],stdout=log,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL,start_new_session=True)
        try:
            deadline=time.monotonic()+600
            while not ready():
                require(proc.poll() is None,"Qwen server exited; see local log")
                require(time.monotonic()<deadline,"Qwen boot timeout")
                time.sleep(2)
            require(proc.poll() is None,"owned model exited")
            yield
        finally:
            if proc.poll() is None:
                proc.terminate()
                try: proc.wait(timeout=20)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()

def validate_classification(obj):
    require(type(obj) is dict and set(obj)==set(CATEGORIES)|{"priority","recommended_action"},"classification schema")
    require(all(obj[k]==v for k,v in CATEGORIES.items()),"model disagrees with audited evidence")
    require(obj["priority"] in PRIORITIES and obj["recommended_action"] in ACTIONS,"unknown model category")
    return obj

def analyze(facts,local):
    instruction=("Classify the audited VCMI report. Technical execution and reproducibility are separate. "
        "No causal intervention was performed. Return only a JSON object with technical PASS or FAIL, repeatability PASS or FAIL, "
        "causal_status PROVED or NOT_PROVED, priority one of "+", ".join(sorted(PRIORITIES))+
        ", recommended_action one of "+", ".join(sorted(ACTIONS))+", and reason (brief Russian text). No commands.")
    response=request("/v1/chat/completions",{"model":ALIAS,"messages":[{"role":"system","content":instruction},{"role":"user","content":json.dumps(facts,ensure_ascii=False)}],"temperature":0.1,"max_tokens":4096,"stream":False},timeout=900)
    save(local/"model-raw.json",response)
    choice=response["choices"][0]
    require(choice.get("finish_reason")!="length","model output truncated")
    raw=choice["message"]["content"].strip()
    fence=chr(96)*3
    if raw.startswith(fence) and raw.endswith(fence):
        raw=raw[len(fence):-len(fence)].strip()
        if raw.startswith("json"): raw=raw[4:].strip()
    obj=json.loads(raw)
    save(local/"model-parsed.json",obj)
    require(type(obj) is dict and type(obj.get("reason")) is str and 0<len(obj["reason"])<=2000,"invalid reasoning")
    return validate_classification({k:v for k,v in obj.items() if k!="reason"})

def publish(local,report):
    with tempfile.TemporaryDirectory(prefix="publish-",dir=local) as d:
        checkout=Path(d)/"repo"
        subprocess.run(["git","clone","--single-branch","--branch",BRANCH,REPO,str(checkout)],check=True,timeout=180)
        require(git(checkout,"branch","--show-current")==BRANCH,"wrong publication branch")
        dst=checkout/REPORT_PATH
        if dst.exists():
            require(dst.read_bytes()==canonical(report),"remote report conflict")
        else:
            dst.parent.mkdir(parents=True,exist_ok=True)
            dst.write_bytes(canonical(report))
            git(checkout,"add","--",REPORT_PATH)
            require(git(checkout,"diff","--cached","--name-only")==REPORT_PATH,"unexpected staged paths")
            git(checkout,"-c","user.name=VCMI Research Controller","-c","user.email=vcmi-research@users.noreply.github.com","commit","-m","RC001 r1: verified diagnostic report")
            git(checkout,"push","origin","HEAD:refs/heads/"+BRANCH)
        git(checkout,"fetch","origin",BRANCH)
        require(git(checkout,"show","FETCH_HEAD:"+REPORT_PATH)==canonical(report).decode().strip(),"remote readback mismatch")
        return git(checkout,"rev-parse","FETCH_HEAD")

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--root",type=Path,required=True)
    p.add_argument("--task-commit",required=True)
    p.add_argument("--model-mode",choices=("start","reuse"),default="start")
    p.add_argument("--dry-run",action="store_true")
    p.add_argument("--publish",action="store_true")
    a=p.parse_args()
    require(not(a.dry_run and a.publish),"dry run cannot publish")
    root=a.root.resolve()
    docs=HERE.parents[1]
    require(re.fullmatch("[0-9a-f]{40}",a.task_commit) is not None,"explicit commit required")
    require(git(docs,"rev-parse","HEAD")==a.task_commit,"checkout must match approved commit")
    require(git(docs,"remote","get-url","origin") in {REPO,"https://github.com/kakavan/VCMI-NeuralAI.git"},"unexpected repository")
    raw=subprocess.check_output(["git","-C",str(docs),"show",a.task_commit+":"+TASK_PATH],timeout=30)
    task=validate_task(json.loads(raw))
    local=root/"data/research-control/RC001/rev-1"
    local.mkdir(parents=True,exist_ok=True)
    with (local/"run.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        facts=audit(root/"archives"/task["archive"],task)
        provenance={"task_id":"RC001","revision":1,"task_commit":a.task_commit,"task_sha256":hashlib.sha256(raw).hexdigest(),"archive_sha256":task["archive_sha256"]}
        save(local/"facts.json",{"provenance":provenance,"facts":facts})
        if a.dry_run:
            print("DRY_RUN_PASS: no model or publication",flush=True)
            return
        report_path=local/"report.json"
        if report_path.exists():
            old=json.loads(report_path.read_text())
            require(old["provenance"]==provenance and old["facts"]==facts,"local report conflict")
            classification=validate_classification(old["model_classification"])
        else:
            require(not (local/"model-attempt.json").exists(),"model already attempted; review before new revision")
            print("MODEL: one bounded analysis call",flush=True)
            with model(root,a.model_mode,local):
                save(local/"model-attempt.json",provenance)
                classification=analyze(facts,local)
        report={"schema":1,"provenance":provenance,"facts":facts,"model_classification":classification,"review_status":"pending","new_battles":0}
        save(report_path,report)
        if a.publish:
            commit=publish(local,report)
            save(local/"publication.json",{"commit":commit,"branch":BRANCH,"path":REPORT_PATH,"report_sha256":digest(report_path)})
            print("PUBLISHED_COMMIT="+commit,flush=True)
            print("REPORT_PATH="+REPORT_PATH,flush=True)
        else:
            print("LOCAL_REPORT_READY; explicit --publish required",flush=True)
        print("RC001_R1A_COMPLETE",flush=True)

if __name__=="__main__":
    main()
