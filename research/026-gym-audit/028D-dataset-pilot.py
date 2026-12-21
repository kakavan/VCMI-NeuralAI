#!/usr/bin/env python3
"""028D: new-army root-action dataset pilot, bounded and fully traced."""
import argparse
import concurrent.futures
import fcntl
import gzip
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import statistics
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import traceback
from tactical_policy028 import choose, POLICIES

HERE=Path(__file__).resolve().parent
WIDTH=8
MAPS=("gym/ml-mini.vmap",)
BASE_ARCHIVE="vcmi-028A-20261221T174126Z-1045434.tar.gz"
BASE_SHA="4ff416ff206310485f0deaeda4efec698a0ca37c6fc6106a9f298b766498a0aa"
CONTINUATION=(88201,88202)
CONT_POLICIES=("attack_first","retaliation_aware")
CAP=32
CASES=tuple({"id":f"D{i+1:02d}","target":30000 if i<8 else 100000,
             "seed":274001+i,"split":"development" if i%8<6 else "validation",
             "desired_step":(1,4,8,12,16,20,6,10)[i%8]} for i in range(16))
MAX_TOTAL=len(CASES)*(2+CAP*len(CONTINUATION)*len(CONT_POLICIES))

def module(name,filename):
    spec=importlib.util.spec_from_file_location(name,HERE/filename)
    m=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m

F=module("parallel026","parallel-pilot.py")
C=module("checker026","batch-pilot.py")
L=module("lifecycle027","027A-lifecycle.py")
require=F.require

def verify(path,spec,reference,action,seed,continuation_policy,control):
    r=C.check(path)
    rows=[json.loads(l) for l in (path/"trace.jsonl").read_text().splitlines()]
    result=json.loads((path/"result.json").read_text())
    pos=2+2*(spec["step"]-1)
    require(rows[:pos]==reference[:pos],"prefix changed")
    require(rows[pos]==dict(reference[pos],chosen=action),"root action changed")
    require(result["exit_strategy"]=="process_boundary","exit strategy")
    if control:
        require(r["fingerprint"]==spec["fingerprint"],"full baseline control changed")
    else:
        require(result["branch_step"]==spec["step"] and result["forced_action"]==action and result["continuation_seed"]==seed and result["continuation_policy"]==continuation_policy,"branch metadata")
    expected=[rows[1]["sha256"]]+[t["sha256"] for t in rows[3:-1:2]]
    decisions=rows[2:-1:2]
    with gzip.open(path/"observations.jsonl.gz","rb") as f:
        for i,h in enumerate(expected):
            line=f.readline()
            require(line.endswith(b"\n") and hashlib.sha256(line[:-1]).hexdigest()==h,"frame hash")
            obs=json.loads(line)
            if i<len(decisions):
                d=decisions[i]
                require(obs["active_action_ids"]==d["legal_ids"],"legal list")
                kind={int(k):v for k,v in d["action_types"].items()}
                if d["step"]!=spec["step"]:
                    use_seed=spec["seed"] if d["step"]<spec["step"] else seed
                    use_policy="attack_first" if d["step"]<spec["step"] else continuation_policy
                    require(choose(obs,d["legal_ids"],kind,use_policy,use_seed,d["step"])==d["chosen"],"choice mismatch")
        require(not f.read(1),"extra frame")
    ini={v["BATTLE_SIDE"]:v["ARMY_VALUE_NOW_REL0"] for v in rows[1]["players"]}
    end={v["BATTLE_SIDE"]:v["ARMY_VALUE_NOW_REL0"] for v in result["players_final"]}
    require(set(ini)==set(end)=={0,1} and min(ini.values())>0,"army values")
    terminal=r["completion"]=="terminal"
    return dict(r,frames=len(expected),enemy_loss_pct=100*(ini[1]-end[1])/ini[1] if terminal else None,own_loss_pct=100*(ini[0]-end[0])/ini[0] if terminal else None)

A=module("tactical028a","028A-tactical-pilot.py")

def select_position(rows,desired):
    choices=[d for d in rows[2:-1:2] if 2<=len(d["legal_ids"])<=CAP]
    return min(choices,key=lambda d:(abs(d["step"]-desired),d["step"])) if choices else None

def make_labels(spec,d,records):
    ids=d["legal_ids"]
    keyed={(r["action"],r["continuation_policy"],r["continuation_seed"]):r for r in records}
    expected={(a,p,s) for a in ids for p in CONT_POLICIES for s in CONTINUATION}
    require(len(records)==len(keyed)==len(expected) and set(keyed)==expected,"rollout coverage")
    require(all(r["status"]=="PASS" and not r["control"] for r in records),"invalid rollout")
    labels=[]
    for a in ids:
        by_policy={}
        for p in CONT_POLICIES:
            g=[keyed[a,p,s] for s in CONTINUATION]
            t=[r for r in g if r["completion"]=="terminal"]
            complete=len(t)==len(g)
            by_policy[p]={"terminal":len(t),"complete":complete,
                "enemy_mean_pct":statistics.mean(r["enemy_loss_pct"] for r in t) if complete else None,
                "own_mean_pct":statistics.mean(r["own_loss_pct"] for r in t) if complete else None,
                "wins":sum(r["win"] is True for r in t),
                "outcomes":[{"seed":r["continuation_seed"],"completion":r["completion"],"enemy_loss_pct":r["enemy_loss_pct"],"own_loss_pct":r["own_loss_pct"],"win":r["win"],"trace_fingerprint":r["fingerprint"]} for r in g]}
        labels.append({"action":a,"type":d["action_types"][str(a)],"by_policy":by_policy})
    complete=all(x["complete"] for a in labels for x in a["by_policy"].values())
    return {"schema":1,"id":spec["id"],"split":spec["split"],"target":spec["target"],"seed":spec["seed"],
            "step":d["step"],"state_sha256":d["sha256"],"initial_sha256":spec["initial"],
            "reference_fingerprint":spec["fingerprint"],"baseline_action":d["chosen"],
            "legal_actions":len(ids),"complete":complete,"labels":labels}

def compact_state(label):
    # Fixed scalar metadata and counts only; complete graphs and detailed labels stay local.
    counts={str(t):sum(a["type"]==t for a in label["labels"]) for t in range(5)}
    return {k:label[k] for k in ("id","split","target","seed","step","state_sha256","initial_sha256","reference_fingerprint","baseline_action","legal_actions","complete")}|{"action_types":counts,
        "terminal_rollouts":sum(x["terminal"] for a in label["labels"] for x in a["by_policy"].values()),
        "label_sha256":hashlib.sha256((json.dumps(label,sort_keys=True,indent=2,allow_nan=False)+"\n").encode()).hexdigest()}

def publish_report(root,compact):
    repo="git@github.com:kakavan/VCMI-NeuralAI.git"
    branch="research-results"
    path="research/control/reports/028D/"+compact["archive_sha256"]+"/report.json"
    payload=json.dumps(compact,sort_keys=True,indent=2,allow_nan=False)+"\n"
    def git(cwd,*args):
        return subprocess.check_output(["git","-C",str(cwd),*args],text=True,timeout=180).strip()
    with tempfile.TemporaryDirectory(prefix="028D-publish-",dir=root/"data") as d:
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
            git(clone,"-c","user.name=VCMI Research Controller","-c","user.email=vcmi-research@users.noreply.github.com","commit","-m","028D: shortlisted root confirmation summary")
            git(clone,"push","origin","HEAD:refs/heads/"+branch)
        git(clone,"fetch","origin",branch)
        require(git(clone,"show","FETCH_HEAD:"+path)==payload.strip(),"remote readback mismatch")
        print("PUBLISHED_COMMIT="+git(clone,"rev-parse","FETCH_HEAD"),flush=True)
        print("REPORT_PATH="+path,flush=True)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--root",type=Path,required=True)
    parser.add_argument("--publish",action="store_true")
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
    require(F.digest(binpath/"libmlclient.so")=="9cfc966e21b7e8dff29b4258f2fc178bb28dd8b278575cbdaa170fc30dceba93","engine changed")
    with (lab/"026C.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        run=root/"data/gym026"/("028D-"+time.strftime("%Y%m%dT%H%M%SZ",time.gmtime())+"-"+str(os.getpid()))
        results=run/"results"
        results.mkdir(parents=True,exist_ok=False)
        slots=run/"private-data"
        slots.mkdir()
        report={"stage":"preflight","pass":False,"workers":WIDTH,"max_planned_runs":MAX_TOTAL,
                "native_shutdown_fixed":False,"scenarios":[]}
        before=None
        rc=1
        os.chdir(gym)
        try:
            src=root/"archives"/BASE_ARCHIVE
            require(F.digest(src)==BASE_SHA,"reference archive mismatch")
            src=root/"archives"/BASE_ARCHIVE
            require(F.digest(src)==BASE_SHA,"028A reference archive mismatch")
            with tarfile.open(src,"r:gz") as t:
                prior=json.load(t.extractfile("results/summary.json"))
            require(prior["pass"] and prior["original_data_unchanged"] and prior["total_runs"]==136,"028A not passed")
            old_initials={r["initial"] for s in prior["scenarios"] for r in s["runs"] if r["policy"]=="attack_first"}
            require(len(old_initials)==32,"old initial inventory")
            report["prior_archive_sha256"]=BASE_SHA
            bwrap=shutil.which("bwrap")
            require(bwrap is not None,"bubblewrap missing")
            before=F.inventory(data)
            F.dump(results/"original-before.json",before)
            map_hash={}
            for name in MAPS:
                p=gym/"maps"/name
                require(p.is_file(),"missing map "+name)
                map_hash[name]=F.digest(p)
            report["map_sha256"]=map_hash
            size=sum(x.get("size",0) for x in before.values())+sum((gym/"maps"/m).stat().st_size for m in MAPS)
            require(shutil.disk_usage(run).free>size*WIDTH+16*1024**3,"insufficient disk headroom")
            for i in range(WIDTH):
                slot=slots/f"slot-{i}"
                subprocess.run(["cp","-a","--reflink=auto",str(data),str(slot)],check=True)
                for name in MAPS:
                    dst=slot/"Maps"/name
                    dst.parent.mkdir(parents=True,exist_ok=True)
                    if dst.exists():
                        require(F.digest(dst)==map_hash[name],"existing map differs")
                    else:
                        shutil.copy2(gym/"maps"/name,dst)
                    require(F.digest(dst)==map_hash[name],"map copy differs")
            probe=results/"namespace-probe"
            probe.mkdir()
            marker=".vcmi027c-probe-"+str(os.getpid())
            require(not (data/marker).exists(),"marker collision")
            for i in range(WIDTH):
                slot=slots/f"slot-{i}"
                cmd=F.command(bwrap,data,slot,probe,[sys.executable,"-c","from pathlib import Path; import sys; Path(sys.argv[1]).write_text(sys.argv[2])",str(data/marker),str(i)])
                p=L.invoke(cmd,F.env_for(probe,binpath,gym),probe/f"probe-{i}.log",30)
                require(p["returncode"]==0 and not p["timeout"] and not p["leftover_group"] and not p["forced_cleanup"],"namespace probe failed")
                require(not (data/marker).exists(),"original data modified")
            for i in range(WIDTH):
                marker_path=slots/f"slot-{i}"/marker
                require(marker_path.read_text()==str(i),"private slot mismatch")
                marker_path.unlink()
            report["stage"]="new-baselines"
            all_rows=[]
            started=time.monotonic()
            guard=threading.Lock()
            def batch(label,jobs,handler):
                stage=results/label
                stage.mkdir()
                records=[]
                stop=threading.Event()
                def lane(slot_id):
                    slot=slots/f"slot-{slot_id}"
                    for index,job in list(enumerate(jobs))[slot_id::WIDTH]:
                        if stop.is_set(): break
                        case=stage/f"job-{index:04d}"
                        case.mkdir()
                        row={"job":index,"slot":slot_id,"status":"failed",**job}
                        try:
                            require(shutil.disk_usage(run).free>8*1024**3,"disk headroom exhausted")
                            args,validator=handler(job,case)
                            cmd=F.command(bwrap,data,slot,case,args)
                            row.update(L.invoke(cmd,F.env_for(case,binpath,gym),case/"process.log"))
                            require(row["returncode"]==0 and not any(row[k] for k in ("timeout","leftover_group","forced_cleanup","group_present_after_cleanup")),"worker failure")
                            row.update(validator(case/"battle"))
                            row["status"]="PASS"
                        except Exception as e:
                            row["error"]=str(e)
                            stop.set()
                        F.dump(case/"supervisor.json",row)
                        with guard:
                            records.append(row)
                            all_rows.append(row)
                            elapsed=time.monotonic()-started
                            F.dump(results/"progress.json",{"attempted":len(all_rows),"stage":label,"runs":all_rows})
                            print(f"PROGRESS {label} {len(records)}/{len(jobs)} total={len(all_rows)} elapsed={elapsed:.1f}s {row['status']} ETA_stage~{elapsed/len(all_rows)*(len(jobs)-len(records)):.1f}s",flush=True)
                with concurrent.futures.ThreadPoolExecutor(max_workers=WIDTH) as pool:
                    for future in [pool.submit(lane,i) for i in range(WIDTH)]: future.result()
                records.sort(key=lambda r:r["job"])
                F.dump(stage/"runs.json",records)
                require(len(records)==len(jobs) and all(r["status"]=="PASS" for r in records),"batch failure")
                return records

            def common(job,case,script):
                return [sys.executable,"-X","faulthandler","-u",str(HERE/script),"--out",str(case/"battle"),
                        "--seed",str(job["seed"]),"--max-steps","500","--map",MAPS[0],"--opponent","StupidAI",
                        "--policy","attack_first","--army-target",str(job["target"])]

            def base_handler(job,case):
                return common(job,case,"028A-tactical-worker.py"),lambda path:A.validate(path,MAPS[0],"StupidAI","attack_first",job["seed"],{},job["target"])

            bases=batch("baselines",list(CASES),base_handler)
            seen=set(old_initials)
            selected=[]
            excluded=[]
            dataset=results/"dataset"
            dataset.mkdir()
            for row in bases:
                spec={k:row[k] for k in ("id","target","seed","split","desired_step")}
                path=results/"baselines"/f"job-{row['job']:04d}"/"battle"
                rows=[json.loads(l) for l in (path/"trace.jsonl").read_text().splitlines()]
                reason=None
                if row["completion"]!="terminal": reason="baseline_not_terminal"
                elif row["initial"] in seen: reason="duplicate_initial_observation"
                seen.add(row["initial"])
                d=select_position(rows,spec["desired_step"])
                if reason is None and d is None: reason="no_eligible_2_to_32_action_position"
                if reason:
                    excluded.append(dict(spec,reason=reason))
                    continue
                spec.update(step=d["step"],hash=d["sha256"],fingerprint=row["fingerprint"],initial=row["initial"],legal_count=len(d["legal_ids"]))
                state_dir=dataset/spec["id"]
                state_dir.mkdir()
                with gzip.open(path/"observations.jsonl.gz","rb") as f:
                    for _ in range(d["step"]): payload=f.readline()
                require(payload.endswith(b"\n") and hashlib.sha256(payload[:-1]).hexdigest()==spec["hash"],"root hash")
                obs=json.loads(payload)
                require(obs["active_action_ids"]==d["legal_ids"],"root legality")
                (state_dir/"graph.json").write_bytes(payload[:-1])
                F.dump(state_dir/"spec.json",spec)
                selected.append((spec,path,rows,d))
            report["excluded"]=excluded
            report["selected"]=[s for s,_,_,_ in selected]
            report["planned_runs"]=len(bases)+len(selected)+sum(s["legal_count"] for s,_,_,_ in selected)*len(CONTINUATION)*len(CONT_POLICIES)
            require(report["planned_runs"]<=MAX_TOTAL,"budget exceeded")
            F.dump(results/"summary.json",report)
            require(len(selected)>=8 and all(sum(s["target"]==t and s["split"]=="validation" for s,_,_,_ in selected)>=1 for t in (30000,100000)),"insufficient eligible scenarios; no replacement seeds")
            require(len({s["hash"] for s,_,_,_ in selected})==len(selected),"duplicate selected root")
            lookup={s["id"]:(s,path,rows,d) for s,path,rows,d in selected}
            def branch_handler(job,case):
                s,path,rows,d=lookup[job["id"]]
                args=common(s,case,"028D-dataset-worker.py")+[
                    "--reference",str(path/"trace.jsonl"),"--branch-step",str(s["step"]),
                    "--force-action",str(job["action"]),"--continuation-seed",str(job["continuation_seed"]),
                    "--continuation-policy",job["continuation_policy"]]
                if job["control"]: args.append("--control")
                return args,lambda p:verify(p,s,rows,job["action"],job["continuation_seed"],job["continuation_policy"],job["control"])
            report["stage"]="controls"
            controls=[{"id":s["id"],"action":d["chosen"],"continuation_policy":"attack_first","continuation_seed":s["seed"],"control":True} for s,_,_,d in selected]
            batch("controls",controls,branch_handler)
            report["control_count"]=len(controls)
            report["stage"]="labels"
            for s,path,rows,d in selected:
                jobs=[{"id":s["id"],"action":a,"continuation_policy":p,"continuation_seed":seed,"control":False}
                      for a in d["legal_ids"] for p in CONT_POLICIES for seed in CONTINUATION]
                records=batch(s["id"]+"-rollouts",jobs,branch_handler)
                label=make_labels(s,d,records)
                dest=dataset/s["id"]/"labels.json"
                # Canonical text matches compact hash.
                dest.write_text(json.dumps(label,sort_keys=True,indent=2,allow_nan=False)+"\n")
                summary=compact_state(label)
                require(F.digest(dest)==summary["label_sha256"],"label hash")
                report["scenarios"].append(summary)
                F.dump(results/"summary.json",report)
            require(len(all_rows)==report["planned_runs"],"incomplete experiment")
            report["total_runs"]=len(all_rows)
            report["total_decisions"]=sum(r["steps"] for r in all_rows)
            report["total_frames"]=sum(r["frames"] for r in all_rows)
            report["terminal_runs"]=sum(r["completion"]=="terminal" for r in all_rows)
            report["elapsed_seconds"]=time.monotonic()-started
            report["stage"]="complete"
            report["pass"]=True
            rc=0
        except BaseException as e:
            report["error"]=repr(e)
            traceback.print_exc()
        finally:
            if before is not None:
                try:
                    after=F.inventory(data)
                    F.dump(results/"original-after.json",after)
                    report["original_data_unchanged"]=before==after
                    if before!=after:
                        report["pass"]=False
                        rc=1
                except Exception as e:
                    report["inventory_error"]=repr(e)
                    report["pass"]=False
                    rc=1
            F.dump(results/"summary.json",report)
            target=root/"archives"/f"vcmi-{run.name}.tar.gz"
            with tarfile.open(target,"w:gz") as t:
                t.add(results,arcname="results")
            print("SUMMARY",json.dumps({k:v for k,v in report.items() if k not in ("controls","scenarios")}),flush=True)
            print("REPORT_ARCHIVE="+str(target),flush=True)
            print(F.digest(target),target,flush=True)
            compact={"schema":1,"experiment":"028D","source_archive_sha256":BASE_SHA,"archive_sha256":F.digest(target),
                     "archive_name":target.name,"task_commit":subprocess.check_output(["git","-C",str(HERE),"rev-parse","HEAD"],text=True).strip(),
                     "technical_pass":rc==0,"stage":report["stage"],"max_planned_runs":MAX_TOTAL,"planned_runs":report.get("planned_runs"),
                     "runs":report.get("total_runs"),"terminal_runs":report.get("terminal_runs"),"decisions":report.get("total_decisions"),"frames":report.get("total_frames"),
                     "original_data_unchanged":report.get("original_data_unchanged"),"continuation_seeds":list(CONTINUATION),
                     "continuation_policies":list(CONT_POLICIES),"control_count":report.get("control_count",0),"states":report["scenarios"],"excluded":report.get("excluded",[])}
            F.dump(root/"archives"/(target.name+".compact.json"),compact)
            print("COMPACT_REPORT="+str(root/"archives"/(target.name+".compact.json")),flush=True)
            if a.publish:
                try:
                    publish_report(root,compact)
                except Exception:
                    traceback.print_exc()
                    print("PUBLICATION_FAILED: local archive and compact report retained",flush=True)
                    if rc==0: rc=2
            print("RESULT",rc,flush=True)
        return rc

if __name__=="__main__":
    sys.exit(main())
