#!/usr/bin/env python3
"""NIGHT031: continuous bounded research batches, explicit local stop, audited data."""
import argparse
import concurrent.futures
import contextlib
import fcntl
import gzip
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import signal
import statistics
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import traceback
import night031 as audit
from night_policy031 import WIDTH, SEED_START, CAP, allowed_modes, choose_mode, select_root, model_choice, history, RULES, record_outcomes
from lesson_maps029 import BASE_SHA, private_map_dir, expected_quantities, render_quantities
from lesson_tempo029 import snapshot, examine
from night_quarantine_r2_029 import checked_mismatch, Unrepeatable, systemic
from night_control029 import verify_control
HERE=Path(__file__).resolve().parent

def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    m=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m

D=module("dataset028d",HERE/"028D1-dataset-pilot.py")
G=module("guard029d",HERE/"029D-guard-pilot.py")
Q=module("night_qwen",HERE.parent/"research-control/controller_night030.py")
F,A,L=D.F,D.A,D.L
require=F.require
APPROVED=json.loads((HERE/"029D-approved-report.json").read_text())
STOP=threading.Event()
class Stopped(Exception):pass

def dump(path,obj):
    tmp=path.with_suffix(".tmp")
    with tmp.open("w") as f:
        json.dump(obj,f,sort_keys=True,indent=2,allow_nan=False)
        f.write("\n");f.flush();os.fsync(f.fileno())
    os.replace(tmp,path)

def publish(root,report):
    branch="research-results"
    rel="research/control/reports/NIGHT031/"+report["session"]+"/"+report["batch_id"]+"/report.json"
    payload=json.dumps(report,sort_keys=True,indent=2,allow_nan=False)+"\n"
    def git(cwd,*args):
        return subprocess.check_output(["git","-C",str(cwd),*args],text=True,timeout=180).strip()
    with tempfile.TemporaryDirectory(prefix="night-publish-",dir=root/"data") as d:
        clone=Path(d)/"repo"
        subprocess.run(["git","clone","--single-branch","--branch",branch,"git@github.com:kakavan/VCMI-NeuralAI.git",str(clone)],check=True,timeout=180)
        require(git(clone,"branch","--show-current")==branch,"publication branch")
        dst=clone/rel
        require(not dst.exists() or dst.read_text()==payload,"immutable report conflict")
        if not dst.exists():
            dst.parent.mkdir(parents=True,exist_ok=True)
            dst.write_text(payload)
            git(clone,"add","--",rel)
            require(git(clone,"diff","--cached","--name-only")==rel,"unexpected staged paths")
            git(clone,"-c","user.name=VCMI Research Controller","-c","user.email=vcmi-research@users.noreply.github.com","commit","-m","NIGHT031 "+report["session"]+" "+report["batch_id"])
            git(clone,"push","origin","HEAD:refs/heads/"+branch)
        git(clone,"fetch","origin",branch)
        require(git(clone,"show","FETCH_HEAD:"+rel)==payload.strip(),"publication readback")
        return git(clone,"rev-parse","FETCH_HEAD")

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--root",type=Path,required=True)
    p.add_argument("--qwen",choices=("off","owned","reuse"),default="off")
    p.add_argument("--publish",action="store_true")
    p.add_argument("--batches",type=int,default=0,help="0=until manual stop")
    p.add_argument("--reserve-gib",type=int,default=40)
    p.add_argument("--recheck-mode",action="append",default=[],choices=audit.MODES)
    a=p.parse_args()
    require(a.batches>=0 and a.reserve_gib>=20,"unsafe limits")
    root=a.root.resolve()
    lab=root/"programs/vcmi-gym026"; gym=lab/"src"; vc=gym/"vcmi"
    binpath=vc/"rel/bin"; data=(binpath/"data").resolve()
    require(data==vc/"data","data path")
    require(Path(sys.prefix).resolve()==(lab/"venv313").resolve(),"engine venv")
    for path,ref in ((gym,"9cdfe841ba9aa6f72a9508ec0c2eafff97efd99b"),(vc,"d5b2e438f2096acf8d9a23002c5e41459c1419ad")):
        require(subprocess.check_output(["git","-C",str(path),"rev-parse","HEAD"],text=True).strip()==ref,"source pin")
    require(F.digest(binpath/"libmlclient.so")=="9cfc966e21b7e8dff29b4258f2fc178bb28dd8b278575cbdaa170fc30dceba93","engine pin")
    source=gym/"maps/gym/ml-mini.vmap"
    require(F.digest(source)==BASE_SHA,"base map pin")
    base=root/"data/night029"
    base.mkdir(parents=True,exist_ok=True)
    stopfile=base/"STOP"
    require(not stopfile.exists(),"STOP exists; remove only for deliberate new start")
    def stopping():return STOP.is_set() or stopfile.exists()
    signal.signal(signal.SIGINT,lambda *_:STOP.set())
    signal.signal(signal.SIGTERM,lambda *_:STOP.set())
    reserve=a.reserve_gib*1024**3
    def gate():
        if stopping():raise Stopped("stop requested")
        if shutil.disk_usage(base).free<reserve:raise Stopped("disk reserve reached")
    task=subprocess.check_output(["git","-C",str(HERE),"rev-parse","HEAD"],text=True).strip()
    with (lab/"026C.lock").open("a") as lock, contextlib.ExitStack() as stack:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        session=time.strftime("%Y%m%dT%H%M%SZ",time.gmtime())+"-"+str(os.getpid())
        out=base/session
        out.mkdir(exist_ok=False)
        print("SESSION="+str(out),flush=True)
        print("STOP_FILE="+str(stopfile),flush=True)
        cursor=base/"next-seed.json"
        seed_next=json.loads(cursor.read_text())["next_seed"] if cursor.exists() else SEED_START
        require(type(seed_next) is int and SEED_START<=seed_next<2000000000,"seed cursor")
        bwrap=shutil.which("bwrap")
        require(bwrap is not None,"bubblewrap missing")
        original=F.inventory(data)
        dump(out/"original-before.json",original)
        gate()
        require(shutil.disk_usage(base).free>reserve+sum(v.get("size",0) for v in original.values())*WIDTH,"private copy disk")
        map_archive=root/"archives"/APPROVED["archive_name"]
        require(F.digest(map_archive)==APPROVED["archive_sha256"],"guard archive")
        map_bytes={}
        with tarfile.open(map_archive,"r:gz") as t:
            for m in APPROVED["maps"]:
                name=Path(m["name"]).name
                raw=t.extractfile("results/maps/"+name).read()
                require(hashlib.sha256(raw).hexdigest()==m["sha256"],"guard map hash")
                map_bytes[name]=raw
        slots=[]
        os.chdir(gym)
        for i in range(WIDTH):
            gate()
            slot=out/f"private-{i}"
            subprocess.run(["cp","-a","--reflink=auto",str(data),str(slot)],check=True)
            dest=private_map_dir(slot)
            shutil.copy2(source,dest/"ml-mini.vmap")
            for name,raw in map_bytes.items():
                target=dest/name
                require(not target.exists(),"map collision")
                target.write_bytes(raw)
            probe=out/f"probe-{i}";probe.mkdir()
            marker=".night029-"+session
            require(not (data/marker).exists(),"probe collision")
            cmd=F.command(bwrap,data,slot,probe,[sys.executable,"-c","from pathlib import Path;import sys;Path(sys.argv[1]).write_text('private')",str(data/marker)])
            st=L.invoke(cmd,F.env_for(probe,binpath,gym),probe/"process.log",30)
            require(st["returncode"]==0 and not any(st[k] for k in ("timeout","leftover_group","forced_cleanup","group_present_after_cleanup")),"namespace probe")
            require(not (data/marker).exists() and (slot/marker).read_text()=="private","namespace isolation")
            (slot/marker).unlink()
            slots.append(slot)
        require(F.inventory(data)==original,"original data changed")
        prior_coverage,coverage,seen=history(base); seen_lock=threading.Lock()
        dump(out/"coverage-before.json",{"prior":prior_coverage,"night030":coverage})
        stats,held=audit.previous(base)
        held.difference_update(a.recheck_mode)
        print("HELD_MODES",sorted(held),flush=True)
        print_lock=threading.Lock()
        model_active=False
        model_disabled=a.qwen=="off"
        proposal=None
        totals={"batches":0,"battles":0,"terminal":0,"decisions":0,"complete_roots":0,"labeled_actions":0}
        index=0
        while not stopping() and (a.batches==0 or index<a.batches):
            try:gate()
            except Stopped as exc:
                print("STOP_REASON",exc,flush=True)
                return 3

            mode=audit.select(audit.available(coverage,held),proposal)
            if mode is None:
                print("NO_INDEPENDENT_MODES",flush=True)
                return 4
            batch_id=f"batch-{index+1:06d}"
            batch=out/batch_id;batch.mkdir()
            # Reserve seeds durably before any battle; never reuse on restart.
            seeds=list(range(seed_next,seed_next+WIDTH))
            seed_next+=WIDTH
            dump(cursor,{"next_seed":seed_next})
            dump(batch/"plan.json",{"mode":mode,"seeds":seeds,"task_commit":task})
            abort=threading.Event()
            counter=[0]
            attempts=[]
            started=time.monotonic()
            print("BATCH",batch_id,mode,seeds,flush=True)
            def run_job(slot,case,worker,args,validator):
                if abort.is_set():raise Stopped("batch halted")
                gate()
                case.mkdir()
                cmd=F.command(bwrap,data,slot,case,[sys.executable,"-X","faulthandler","-u",str(HERE/worker),"--out",str(case/"battle"),*args])
                row={"status":"failed","job":case.name,"seed":int(case.parent.name.split("-")[-1])}
                try:
                    row.update(L.invoke(cmd,F.env_for(case,binpath,gym),case/"process.log"))
                    if worker=="NIGHT029R2-branch-worker.py":
                        diag=checked_mismatch(row,case/"battle",args[args.index("--reference")+1],int(args[args.index("--branch-step")+1]))
                        if diag is not None:
                            row.update(status="QUARANTINED",diagnostic=diag)
                            raise Unrepeatable(diag)
                    require(row["returncode"]==0 and not any(row[k] for k in ("timeout","leftover_group","forced_cleanup","group_present_after_cleanup")),"worker failure")
                    row.update(validator(case/"battle"))
                    row["status"]="PASS"
                except Unrepeatable as e:
                    row.update(status="QUARANTINED",diagnostic=e.diagnostic)
                    raise
                except BaseException as e:
                    abort.set()
                    row["error_type"]=type(e).__name__
                    dump(case/"error.json",{"error":str(e)})
                    raise
                finally:
                    dump(case/"supervisor.json",row)
                    with print_lock:
                        counter[0]+=1
                        attempts.append(dict(row))
                        print("BATTLE",batch_id,counter[0],case.parent.name,case.name,row["status"],"elapsed_s",round(time.monotonic()-started),flush=True)
                return row
            def lane(i):
                seed=seeds[i]
                slot=slots[i]
                lane_dir=batch/f"seed-{seed}";lane_dir.mkdir()
                rows=[]
                result={"seed":seed,"status":"partial","mode":mode,"runs":rows}
                try:
                    if mode=="guard":
                        enemy=25 if i<4 else 50
                        n=(0,1,3,5)[i%4]
                        m=next(x for x in APPROVED["maps"] if x["enemy"]==enemy and x["split"]==n)
                        require(F.digest(slot/"Maps"/m["name"])==m["sha256"],"map changed")
                        for pol in ("retaliation_aware","guard_approach"):
                            args=["--seed",str(seed),"--max-steps","500","--map",m["name"],"--opponent","StupidAI","--policy",pol,"--army-target","0","--split",str(n),"--enemy",str(enemy)]
                            def validate(path):
                                r=G.validate(path,m["name"],pol,seed,n,enemy)
                                ds=[json.loads(l) for l in (path/"trace.jsonl").read_text().splitlines()][2:-1:2]
                                snaps=[snapshot((path/f"render-{d['step']:03d}.txt").read_text()) for d in ds]
                                r.update(examine(ds,snaps))
                                dump(path/"slot-observations.json",[dict(s,step=d["step"],state_sha256=d["sha256"]) for d,s in zip(ds,snaps)])
                                return r
                            row=run_job(slot,lane_dir/pol,"029E-tempo-worker.py",args,validate)
                            rows.append(row)
                        x,y=rows
                        require(x["initial"]==y["initial"],"guard initial mismatch")
                        complete=x["completion"]==y["completion"]=="terminal"
                        result.update(enemy=enemy,layout=n,complete=complete,
                            enemy_diff_pct=y["enemy_loss_pct"]-x["enemy_loss_pct"] if complete else None,
                            own_diff_pct=y["own_loss_pct"]-x["own_loss_pct"] if complete else None,
                            shoot_diff=y["shooter_actions"]-x["shooter_actions"],
                            retaliation_opportunities=sum(r["retaliation_opportunity_count"] for r in rows),
                            overrides=y["guard_overrides"])
                    else:
                        target=30000 if i<4 else 100000
                        require(F.digest(slot/"Maps/gym/ml-mini.vmap")==BASE_SHA,"random map changed")
                        args=["--seed",str(seed),"--max-steps","500","--map","gym/ml-mini.vmap","--opponent","StupidAI","--policy","attack_first","--army-target",str(target)]
                        refpath=lane_dir/"baseline"/"battle"
                        ref=run_job(slot,lane_dir/"baseline","028A-tactical-worker.py",args,lambda path:A.validate(path,"gym/ml-mini.vmap","StupidAI","attack_first",seed,{},target))
                        rows.append(ref)
                        result.update(target=target,initial=ref["initial"],split="development" if seed%5 else "validation")
                        with seen_lock:
                            duplicate=ref["initial"] in seen
                            seen.add(ref["initial"])
                        reference=[json.loads(l) for l in (refpath/"trace.jsonl").read_text().splitlines()]
                        d=select_root(reference,mode,seed,refpath) if ref["completion"]=="terminal" and not duplicate else None
                        if d is None:
                            result.update(status="excluded",reason="duplicate" if duplicate else "nonterminal_or_no_eligible_root")
                            return result
                        result["selected_root"]=True
                        spec={"id":f"N{seed}","split":result["split"],"target":target,"seed":seed,"step":d["step"],"initial":ref["initial"],"fingerprint":ref["fingerprint"]}
                        def branch(action,pol,s,control,tag):
                            more=["--reference",str(refpath/"trace.jsonl"),"--branch-step",str(d["step"]),"--force-action",str(action),"--continuation-seed",str(s),"--continuation-policy",pol]+(["--control"] if control else [])
                            def validate(path):
                                verified,diag=verify_control(D.verify,A.validate,path,spec,reference,action,s,pol,control)
                                if diag is not None:
                                    raise Unrepeatable(diag)
                                return verified
                            def replay(name):
                                return run_job(slot,lane_dir/name,"NIGHT029R2-branch-worker.py",args+more,validate)
                            try:
                                rr=replay(tag)
                            except Unrepeatable as mismatch:
                                diag=mismatch.diagnostic
                                if diag["category"]!="full_control_mismatch":
                                    diff=audit.compare(lane_dir,lane_dir/tag,diag)
                                    dump(lane_dir/"frame-diff.json",diff)
                                    print("FRAME_DIFF",seed,diff["changed_fields"],diff["sample"][:2],flush=True)
                                result["retry"],detail=audit.retry_once(replay,tag,diag,Unrepeatable)
                                dump(lane_dir/"retry.json",dict(job=tag,outcome=result["retry"],detail=detail))
                                print("RECHECK",seed,result["retry"],flush=True)
                                raise
                            rr.update(action=action,continuation_policy=pol,continuation_seed=s,control=control)
                            # Add join metadata to durable supervisor record.
                            dump(lane_dir/tag/"supervisor.json",rr)
                            rows.append(rr)
                            return rr
                        branch(d["chosen"],"attack_first",seed,True,"control")
                        records=[]
                        for act in d["legal_ids"]:
                            for pol in D.CONT_POLICIES:
                                for s in D.CONTINUATION:
                                    records.append(branch(act,pol,s,False,f"a{act}-{pol}-s{s}"))
                        label=D.make_labels(spec,d,records)
                        ds=lane_dir/"dataset";ds.mkdir()
                        with gzip.open(refpath/"observations.jsonl.gz","rb") as f:
                            for _ in range(d["step"]): payload=f.readline()
                        require(payload.endswith(b"\n") and hashlib.sha256(payload[:-1]).hexdigest()==d["sha256"],"root frame hash")
                        (ds/"graph.json").write_bytes(payload[:-1])
                        dump(ds/"labels.json",label)
                        # compact_state uses canonical JSON + newline, same as dump.
                        meta=D.compact_state(label)
                        require(F.digest(ds/"labels.json")==meta["label_sha256"],"label hash")
                        result["label"]=meta
                    result["status"]="PASS"
                except Unrepeatable as e:
                    result.update(status="quarantined",reason=e.diagnostic["category"],diagnostic=e.diagnostic)
                    # All branches of this root are excluded, even earlier passes.
                    print("ROOT_QUARANTINED",seed,e.diagnostic["category"],"step",e.diagnostic["step"],flush=True)
                except Stopped as e:
                    result["reason"]=str(e)
                except BaseException as e:
                    abort.set()
                    result["status"]="failed";result["error_type"]=type(e).__name__
                    traceback.print_exc()
                finally:
                    dump(lane_dir/"lane.json",result)
                return result
            with concurrent.futures.ThreadPoolExecutor(max_workers=WIDTH) as pool:
                lanes=list(pool.map(lane,range(WIDTH)))
            # Only completed roots with complete labels count as learning data.

            labels=[x["label"] for x in lanes if x["status"]=="PASS" and "label" in x and x["label"]["complete"]]
            original_ok=F.inventory(data)==original and F.digest(source)==BASE_SHA
            quarantined=sum(x["status"]=="quarantined" for x in lanes)
            selected=sum(x.get("selected_root",False) for x in lanes)
            systemic_failure=systemic(quarantined,selected)
            status=audit.classification(lanes,abort.is_set(),original_ok,systemic_failure)
            failed=status=="FAILED"
            if status=="ISOLATED":
                held.add(mode)
                print("MODE_ISOLATED",mode,quarantined,selected,flush=True)
            allrows=audit.separate(batch,lanes,status)
            if status!="PASS":labels=[]
            dump(batch/"attempts.json",attempts)
            compact_lanes=[]
            for x in lanes:
                z={k:v for k,v in x.items() if k!="runs"}
                if "isolated_path" in x:z.pop("label",None)
                z["battles"]=len(x["runs"])
                z["terminal"]=sum(r["completion"]=="terminal" for r in x["runs"])
                compact_lanes.append(z)
            facts={"mode":mode,"status":status,"battles":len(allrows),"terminal":sum(r["completion"]=="terminal" for r in allrows),
                   "decisions":sum(r["steps"] for r in allrows),"frames":sum(r["frames"] for r in allrows),
                   "complete_roots":len(labels),"labeled_actions":sum(l["legal_actions"] for l in labels),
                   "action_types":{str(t):sum(l["action_types"][str(t)] for l in labels) for t in range(5)},
                   "excluded":sum(x["status"]=="excluded" for x in lanes),
                   "attempted":len(attempts),"worker_passed":sum(r["status"]=="PASS" for r in attempts),
                   "worker_failed":sum(r["status"]=="failed" for r in attempts),
                   "worker_quarantined":sum(r["status"]=="QUARANTINED" for r in attempts),
                   "quarantined_roots":quarantined,"selected_roots":selected,"systemic_failure":systemic_failure,
                   "lanes":compact_lanes}
            if status=="PASS":
                try:
                    print("TEMPO_AUDIT_BEGIN",batch_id,flush=True)
                    audit_env=F.env_for(batch,binpath,gym)
                    subprocess.run([sys.executable,"-u",str(HERE/"tempo030.py"),"--batch",str(batch)],env=audit_env,check=True,timeout=1800)
                    tempo=json.loads((batch/"tempo-summary.json").read_text())
                    require(tempo["audited_battles"]==facts["battles"],"tempo audit count")
                    facts["tempo"]=tempo
                except Exception:
                    traceback.print_exc()
                    failed=True;status="FAILED";facts["status"]=status
                original_ok=F.inventory(data)==original and F.digest(source)==BASE_SHA
                if not original_ok:failed=True;status="FAILED";facts["status"]=status
            # On failed batches do not promote any labels to accepted totals.
            if status=="PASS":
                totals["batches"]+=1
                for k in ("battles","terminal","decisions","complete_roots","labeled_actions"):totals[k]+=facts[k]
            # Manifest covers local evidence, without copying bulky traces to GitHub.
            audit.account(stats,facts)
            manifest=F.inventory(batch)
            dump(batch/"manifest.json",manifest)
            report={"held_modes":sorted(held),"replay_stats":stats,"schema":1,"experiment":"NIGHT031","session":session,"batch_id":batch_id,"task_commit":task,
                    "seed_range":seeds,"original_data_unchanged":original_ok,"manifest_sha256":F.digest(batch/"manifest.json"),
                    "facts":facts,"accepted_session_totals":dict(totals),"elapsed_seconds":time.monotonic()-started}
            dump(batch/"report-before-qwen.json",report)
            if status=="PASS":
                cov=coverage[mode]
                cov["batches"]+=1
                for k,source_key in (("roots","complete_roots"),("actions","labeled_actions"),("battles","battles"),("excluded","excluded"),("quarantined","quarantined_roots")):
                    cov[k]+=facts[source_key]
                for t in range(5):cov["types"][t]+=facts["action_types"][str(t)]
                record_outcomes(cov,facts)
            next_allowed=audit.available(coverage,held)
            report["coverage"]={"prior":prior_coverage,"night030":coverage}
            report["qwen_threads"]={"generation":12,"prompt":16} if a.qwen=="owned" else None
            proposal=None
            if status=="PASS" and not stopping() and not model_disabled:
                try:
                    print("QWEN_BEGIN",batch_id,flush=True)
                    if not model_active:
                        stack.enter_context(Q.model(root,"reuse" if a.qwen=="reuse" else "owned",out))
                        model_active=True
                    prompt=("You are a VCMI research analyst. Prioritize terminal enemy army damage, own losses secondary. "
                            "These are conditional simulations, not proof of optimal tactics. Compare cumulative coverage, early own/enemy loss, and paired outcomes. Best observed action is exploratory. Same observed interval does not establish exact hit order. Choose next_mode only from allowed_modes. "
                            "Return ONLY JSON with next_mode and reason (brief Russian text <=1000 chars). No commands, no source changes.")
                    payload={"facts":{k:v for k,v in facts.items() if k!="lanes"},"totals":totals,"prior_coverage":prior_coverage,"night030_coverage":coverage,"family_definitions":RULES,"allowed_modes":next_allowed,
                             "tactical_hypotheses":(HERE.parent/"028-tactics/TACTICAL-PRINCIPLES.md").read_text(),
                             "cumulative_outcomes":{k:v.get("outcomes",{}) for k,v in coverage.items()}}
                    qstart=time.monotonic()
                    answer=Q.request("/v1/chat/completions",{"model":Q.ALIAS,"messages":[{"role":"system","content":prompt},{"role":"user","content":json.dumps(payload,ensure_ascii=False)}],"temperature":0.1,"max_tokens":1500,"stream":False},timeout=300)
                    dump(batch/"qwen-raw.json",answer)
                    report["qwen_measurement"]={"request_seconds":time.monotonic()-qstart,"usage":answer.get("usage"),"timings":answer.get("timings")}
                    choice=answer["choices"][0]
                    require(choice.get("finish_reason")!="length","Qwen truncated")
                    raw=choice["message"]["content"].strip()
                    fence=chr(96)*3
                    if raw.startswith(fence) and raw.endswith(fence):
                        raw=raw[len(fence):-len(fence)].strip()
                        if raw.startswith("json"):raw=raw[4:].strip()
                    proposal,reason=model_choice(json.loads(raw),next_allowed)
                    report["qwen"]={"status":"accepted","next_mode":proposal,"reason":reason}
                    print("QWEN_ACCEPTED",batch_id,proposal,reason,flush=True)
                except Exception as e:
                    report["qwen"]={"status":"fallback","error_type":type(e).__name__}
                    print("QWEN_FALLBACK",type(e).__name__,flush=True)
                    if not model_active:model_disabled=True
            else:
                report["qwen"]={"status":"skipped"}
            report["next_mode"]=audit.select(next_allowed,proposal)
            dump(batch/"report.json",report)
            dump(out/"totals.json",totals)
            print("BATCH_RESULT",json.dumps({k:v for k,v in facts.items() if k!="lanes"}),"TOTAL",json.dumps(totals),flush=True)
            if a.publish:
                try:
                    commit=publish(root,report)
                    dump(batch/"publication.json",{"commit":commit})
                    print("PUBLISHED_COMMIT="+commit,flush=True)
                except Exception:
                    traceback.print_exc()
                    print("PUBLICATION_FAILED: local report retained; stopping",flush=True)
                    return 2
            if failed:return 1
            if status=="STOPPED":
                print("STOP_REASON",[l.get("reason") for l in lanes if l["status"]=="partial"],flush=True)
                if not stopping():return 3
                break
            index+=1
        dump(out/"original-after.json",F.inventory(data))
        require(F.inventory(data)==original and F.digest(source)==BASE_SHA,"original data changed")
        print("NIGHT_STOPPED",json.dumps(totals),flush=True)
        return 0
if __name__=="__main__":
    code=1
    try:
        code=main()
    finally:
        message=f"NIGHT031 остановлен, код {code}"
        print(message,flush=True)
        try:
            if shutil.which("notify-send") and (os.getenv("DISPLAY") or os.getenv("WAYLAND_DISPLAY")):
                subprocess.run(["notify-send","-u","critical","VCMI",message],timeout=5)
        except (OSError,subprocess.TimeoutExpired):
            pass
    raise SystemExit(code)
