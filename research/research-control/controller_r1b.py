#!/usr/bin/env python3
"""RC001 r2: acknowledge a reviewed correction, without executing any experiment."""
import argparse
import fcntl
import hashlib
import json
from pathlib import Path
import re
import subprocess
import controller_r1a as c

TASK_PATH="research/control/tasks/RC001/2.json"
REPORT_PATH="research/control/reports/RC001/2/report.json"
PREVIOUS_PATH="research/control/reports/RC001/1/report.json"
APPROVED={"schema":1,"id":"RC001","revision":2,"command":"REVISE","operation":"acknowledge_review","previous_report_commit":"bc5ce305d15a5e9f3a86ecb9cbc43ed00b8a726a","previous_report_blob":"451dacf1e9be3adf2a28a75620f31b00d624bf13","approved_priority":"reproducible_tactics","approved_action":"continue_stupidai","max_model_calls":1,"max_new_battles":0}
EXPECTED={"technical":"PASS","repeatability":"FAIL","causal_status":"NOT_PROVED",
          "priority":"reproducible_tactics","recommended_action":"continue_stupidai"}

def validate_task(obj):
    c.require(type(obj) is dict and obj==APPROVED and all(type(obj[k]) is type(v) for k,v in APPROVED.items()),"unapproved revision")
    return obj

def validate_ack(obj):
    c.require(type(obj) is dict and obj==EXPECTED,"correction not acknowledged or facts changed")
    return obj

def analyze(previous,local):
    instruction=("A supervisor reviewed your RC001 revision 1. Preserve all factual classifications. "
        "The approved priority is reproducible_tactics and approved action is continue_stupidai. "
        "Defer further BattleAI RNG debugging, do not claim the cause is proven. "
        "This is an acknowledgement only, not permission to run battles or change code. "
        "Return only JSON keys technical, repeatability, causal_status, priority, recommended_action. "
        "No additional keys, no commands.")
    response=c.request("/v1/chat/completions",{"model":c.ALIAS,"messages":[{"role":"system","content":instruction},{"role":"user","content":json.dumps({"previous_report":previous,"approved_revision":APPROVED},ensure_ascii=False)}],"temperature":0.1,"max_tokens":4096,"stream":False},timeout=900)
    c.save(local/"model-raw.json",response)
    choice=response["choices"][0]
    c.require(choice.get("finish_reason")!="length","model output truncated")
    raw=choice["message"]["content"].strip()
    fence=chr(96)*3
    if raw.startswith(fence) and raw.endswith(fence):
        raw=raw[len(fence):-len(fence)].strip()
        if raw.startswith("json"): raw=raw[4:].strip()
    obj=json.loads(raw)
    c.save(local/"model-parsed.json",obj)
    return validate_ack(obj)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--root",type=Path,required=True)
    p.add_argument("--task-commit",required=True)
    p.add_argument("--model-mode",choices=("start","reuse"),default="start")
    p.add_argument("--dry-run",action="store_true")
    p.add_argument("--publish",action="store_true")
    a=p.parse_args()
    c.require(not(a.dry_run and a.publish),"dry run cannot publish")
    root=a.root.resolve()
    docs=Path(__file__).resolve().parents[2]
    c.require(re.fullmatch("[0-9a-f]{40}",a.task_commit) is not None,"explicit commit required")
    c.require(c.git(docs,"rev-parse","HEAD")==a.task_commit,"checkout must match approved commit")
    c.require(c.git(docs,"remote","get-url","origin") in {c.REPO,"https://github.com/kakavan/VCMI-NeuralAI.git"},"unexpected repository")
    raw=subprocess.check_output(["git","-C",str(docs),"show",a.task_commit+":"+TASK_PATH],timeout=30)
    task=validate_task(json.loads(raw))
    c.git(docs,"fetch","origin",c.BRANCH)
    previous_commit=task["previous_report_commit"]
    subprocess.run(["git","-C",str(docs),"merge-base","--is-ancestor",previous_commit,"FETCH_HEAD"],check=True,timeout=30)
    c.require(c.git(docs,"rev-parse",previous_commit+":"+PREVIOUS_PATH)==task["previous_report_blob"],"previous report blob changed")
    prior_raw=subprocess.check_output(["git","-C",str(docs),"show",previous_commit+":"+PREVIOUS_PATH],timeout=30)
    prior=json.loads(prior_raw)
    c.require(prior["provenance"]["task_id"]=="RC001" and prior["provenance"]["revision"]==1 and prior["new_battles"]==0,"previous report provenance")
    c.validate_classification(prior["model_classification"])
    facts=c.audit(root/"archives"/c.APPROVED["archive"],c.APPROVED)
    c.require(facts==prior["facts"],"previous facts do not match re-audit")
    provenance={"task_id":"RC001","revision":2,"task_commit":a.task_commit,"task_sha256":hashlib.sha256(raw).hexdigest(),
                "previous_report_commit":previous_commit,"previous_report_sha256":hashlib.sha256(prior_raw).hexdigest(),"archive_sha256":c.APPROVED["archive_sha256"]}
    local=root/"data/research-control/RC001/rev-2"
    local.mkdir(parents=True,exist_ok=True)
    with (local/"run.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        c.save(local/"facts.json",{"provenance":provenance,"facts":facts})
        if a.dry_run:
            print("REVISION_2_DRY_RUN_PASS",flush=True)
            return
        path=local/"report.json"
        if path.exists():
            old=json.loads(path.read_text())
            c.require(old["provenance"]==provenance and old["facts"]==facts,"local revision conflict")
            ack=validate_ack(old["model_classification"])
        else:
            c.require(not (local/"model-attempt.json").exists(),"model already attempted; review before retry")
            print("MODEL: acknowledge approved correction",flush=True)
            with c.model(root,a.model_mode,local):
                c.save(local/"model-attempt.json",provenance)
                ack=analyze(prior,local)
        report={"schema":1,"provenance":provenance,"facts":facts,"model_classification":ack,
                "review_status":"pending","acknowledged_revision":2,"new_battles":0}
        c.save(path,report)
        if a.publish:
            # Reuse the restricted publisher with only the new immutable report path.
            c.REPORT_PATH=REPORT_PATH
            commit=c.publish(local,report)
            c.save(local/"publication.json",{"commit":commit,"branch":c.BRANCH,"path":REPORT_PATH,"report_sha256":c.digest(path)})
            print("PUBLISHED_COMMIT="+commit,flush=True)
        else:
            print("LOCAL_REPORT_READY; explicit --publish required",flush=True)
        print("RC001_REVISION_2_COMPLETE",flush=True)

if __name__=="__main__":
    main()
