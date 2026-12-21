#!/usr/bin/env python3
"""028B: exhaustive root actions at three pinned development positions."""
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
STATES=[{"id":"S01","target":30000,"seed":272006,"step":9,"legal_count":24,"hash":"92e60586fe8d39fdb1231e3726f1b7362c7e6e10b7e2f739004051aa38e509b8","fingerprint":"54513a5eaa2130e113f449be39f9dd4dee3d5b5c803615cbd828e0ec4659dd46","source":"development-30000-main/attack_first-272006","picks":{"attack_first":752,"maximum_damage":753,"kill_priority":753,"retaliation_aware":753}},{"id":"S02","target":30000,"seed":272007,"step":6,"legal_count":26,"hash":"1df3ca66ba13cff787396c9b5ac4565603e92125a04e2b16c468e935ae0c99f4","fingerprint":"dcc909f894c8c997ab6b5d8d0fb71b98b30c8164e7f20c1c6e2e964217d09a02","source":"development-30000-main/attack_first-272007","picks":{"attack_first":529,"maximum_damage":529,"kill_priority":530,"retaliation_aware":529}},{"id":"S03","target":100000,"seed":272007,"step":6,"legal_count":32,"hash":"bce02b4e02338a7165c2f2d52e4187d87377caa9d7ea1a0ae85203e20995cf42","fingerprint":"fe685a4ce208051ea4a40a6e602c121170df852a48adb90b6800c9328e06ac80","source":"development-100000-main/attack_first-272007","picks":{"attack_first":510,"maximum_damage":511,"kill_priority":511,"retaliation_aware":511}}]
CONTINUATION=(88001,88002,88003,88004)
TOTAL=len(STATES)+sum(x["legal_count"] for x in STATES)*len(CONTINUATION)

def module(name,filename):
    spec=importlib.util.spec_from_file_location(name,HERE/filename)
    m=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m

F=module("parallel026","parallel-pilot.py")
C=module("checker026","batch-pilot.py")
L=module("lifecycle027","027A-lifecycle.py")
require=F.require

def verify(path,spec,reference,action,seed,control):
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
        require(result["branch_step"]==spec["step"] and result["forced_action"]==action and result["continuation_seed"]==seed,"branch metadata")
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
                    require(choose(obs,d["legal_ids"],kind,"attack_first",use_seed,d["step"])==d["chosen"],"choice mismatch")
        require(not f.read(1),"extra frame")
    ini={v["BATTLE_SIDE"]:v["ARMY_VALUE_NOW_REL0"] for v in rows[1]["players"]}
    end={v["BATTLE_SIDE"]:v["ARMY_VALUE_NOW_REL0"] for v in result["players_final"]}
    require(set(ini)==set(end)=={0,1} and min(ini.values())>0,"army values")
    terminal=r["completion"]=="terminal"
    return dict(r,frames=len(expected),enemy_loss_pct=100*(ini[1]-end[1])/ini[1] if terminal else None,own_loss_pct=100*(ini[0]-end[0])/ini[0] if terminal else None)

def summarize(spec,reference,records):
    d=reference[2+2*(spec["step"]-1)]
    actions=[]
    baseline=d["chosen"]
    for a in d["legal_ids"]:
        g=[r for r in records if r["action"]==a and not r["control"]]
        term=[r for r in g if r["completion"]=="terminal" and r["status"]=="PASS"]
        require(len(g)==len(CONTINUATION) and {r["continuation_seed"] for r in g}==set(CONTINUATION),"missing rollout")
        complete=len(term)==len(CONTINUATION)
        enemy=[r["enemy_loss_pct"] for r in term]
        own=[r["own_loss_pct"] for r in term]
        base={r["continuation_seed"]:r for r in records if r["action"]==baseline and not r["control"] and r["completion"]=="terminal" and r["status"]=="PASS"}
        diffs=[r["enemy_loss_pct"]-base[r["continuation_seed"]]["enemy_loss_pct"] for r in term if r["continuation_seed"] in base]
        actions.append({"action":a,"type":d["action_types"][str(a)],"terminal":len(term),"complete":complete,
            "enemy_mean_pct":statistics.mean(enemy) if complete else None,"enemy_min_pct":min(enemy) if complete else None,"enemy_max_pct":max(enemy) if complete else None,
            "own_mean_pct":statistics.mean(own) if complete else None,"wins":sum(r["win"] is True for r in term),
            "paired_baseline_count":len(diffs),"mean_paired_enemy_diff_pct":statistics.mean(diffs) if len(diffs)==len(CONTINUATION) else None})
    ranked=sorted((r for r in actions if r["complete"]),key=lambda r:(-r["enemy_mean_pct"],r["own_mean_pct"],r["action"]))
    return {"id":spec["id"],"target":spec["target"],"seed":spec["seed"],"step":spec["step"],"state_sha256":spec["hash"],
            "baseline_action":baseline,"heuristic_actions":spec["picks"],"legal_actions":len(actions),"complete_actions":len(ranked),"actions":actions,
            "best_action":ranked[0]["action"] if len(ranked)==len(actions) else None}

def publish_report(root,compact):
    repo="git@github.com:kakavan/VCMI-NeuralAI.git"
    branch="research-results"
    path="research/control/reports/028B/"+compact["archive_sha256"]+"/report.json"
    payload=json.dumps(compact,sort_keys=True,indent=2,allow_nan=False)+"\n"
    def git(cwd,*args):
        return subprocess.check_output(["git","-C",str(cwd),*args],text=True,timeout=180).strip()
    with tempfile.TemporaryDirectory(prefix="028B-publish-",dir=root/"data") as d:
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
            git(clone,"-c","user.name=VCMI Research Controller","-c","user.email=vcmi-research@users.noreply.github.com","commit","-m","028B: verified root action rollout summary")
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
        run=root/"data/gym026"/("028B-"+time.strftime("%Y%m%dT%H%M%SZ",time.gmtime())+"-"+str(os.getpid()))
        results=run/"results"
        results.mkdir(parents=True,exist_ok=False)
        slots=run/"private-data"
        slots.mkdir()
        report={"stage":"preflight","pass":False,"workers":WIDTH,"planned_runs":TOTAL,
                "native_shutdown_fixed":False,"scenarios":[]}
        before=None
        rc=1
        os.chdir(gym)
        try:
            src=root/"archives"/BASE_ARCHIVE
            require(F.digest(src)==BASE_SHA,"reference archive mismatch")
            reference={}
            report["prior_archive_sha256"]=BASE_SHA
            refs=results/"references"
            refs.mkdir()
            with tarfile.open(src,"r:gz") as t:
                prior=json.load(t.extractfile("results/summary.json"))
                require(prior["pass"] and prior["original_data_unchanged"] and prior["total_runs"]==136,"028A not passed")
                for spec in STATES:
                    name=spec["id"]
                    path=refs/name
                    path.mkdir()
                    base="results/"+spec["source"]
                    for n in ("trace.jsonl","result.json"):
                        (path/n).write_bytes(t.extractfile(base+"/battle/"+n).read())
                    r=C.check(path)
                    rows=[json.loads(l) for l in (path/"trace.jsonl").read_text().splitlines()]
                    pos=2+2*(spec["step"]-1)
                    d=rows[pos]
                    require(r["fingerprint"]==spec["fingerprint"] and r["seed"]==spec["seed"] and r["completion"]=="terminal","reference fingerprint")
                    require(d["sha256"]==spec["hash"] and len(d["legal_ids"])==spec["legal_count"],"reference branch state")
                    require(rows[0]["policy"]=="attack_first" and rows[0]["army_config"]["random_army_value_min"]==spec["target"],"reference metadata")
                    with gzip.GzipFile(fileobj=t.extractfile(base+"/battle/observations.jsonl.gz")) as f:
                        for i in range(spec["step"]): payload=f.readline()
                    require(hashlib.sha256(payload[:-1]).hexdigest()==spec["hash"],"reference graph hash")
                    obs=json.loads(payload)
                    kind={int(k):v for k,v in d["action_types"].items()}
                    require({p:choose(obs,d["legal_ids"],kind,p,spec["seed"],spec["step"]) for p in POLICIES}==spec["picks"],"reference recommendations changed")
                    (path/"branch-observation.json").write_bytes(payload[:-1])
                    reference[name]=(path,rows)
                    F.dump(path/"spec.json",spec)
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
            require(shutil.disk_usage(run).free>size*WIDTH+4*1024**3,"insufficient disk headroom")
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
            report["stage"]="branches"
            all_rows=[]
            started=time.monotonic()
            guard=threading.Lock()
            def execute(spec,control):
                name=spec["id"]
                refpath,rows=reference[name]
                decision=rows[2+2*(spec["step"]-1)]
                jobs=[(decision["chosen"],spec["seed"])] if control else [(act,seed) for act in decision["legal_ids"] for seed in CONTINUATION]
                stage=results/(name+("-control" if control else "-rollouts"))
                stage.mkdir()
                records=[]
                stop=threading.Event()
                def lane(slot_id):
                    slot=slots/f"slot-{slot_id}"
                    for act,seed in jobs[slot_id::WIDTH]:
                        if stop.is_set(): break
                        case=stage/f"action-{act}-seed-{seed}"
                        case.mkdir()
                        row={"state":name,"action":act,"continuation_seed":seed,"control":control,"slot":slot_id,"status":"failed"}
                        try:
                            args=[sys.executable,"-X","faulthandler","-u",str(HERE/"028B-branch-worker.py"),"--out",str(case/"battle"),
                                  "--seed",str(spec["seed"]),"--max-steps","500","--map",MAPS[0],"--opponent","StupidAI","--policy","attack_first",
                                  "--army-target",str(spec["target"]),"--reference",str(refpath/"trace.jsonl"),"--branch-step",str(spec["step"]),"--force-action",str(act),"--continuation-seed",str(seed)]
                            if control: args.append("--control")
                            cmd=F.command(bwrap,data,slot,case,args)
                            row.update(L.invoke(cmd,F.env_for(case,binpath,gym),case/"process.log"))
                            require(row["returncode"]==0 and not row["timeout"] and not row["leftover_group"] and not row["forced_cleanup"] and not row["group_present_after_cleanup"],"worker failure")
                            row.update(verify(case/"battle",spec,rows,act,seed,control))
                            row["status"]="PASS"
                        except Exception as e:
                            row["error"]=str(e)
                            stop.set()
                        F.dump(case/"supervisor.json",row)
                        with guard:
                            records.append(row)
                            all_rows.append(row)
                            elapsed=time.monotonic()-started
                            F.dump(results/"progress.json",{"attempted":len(all_rows),"runs":all_rows})
                            print(f"PROGRESS {len(all_rows)}/{TOTAL} {name} action={act} continuation={seed} {row['status']} ETA~{elapsed/len(all_rows)*(TOTAL-len(all_rows)):.1f}s",flush=True)
                with concurrent.futures.ThreadPoolExecutor(max_workers=WIDTH) as pool:
                    for future in [pool.submit(lane,i) for i in range(WIDTH)]: future.result()
                records.sort(key=lambda r:(r["action"],r["continuation_seed"]))
                F.dump(stage/"runs.json",records)
                require(len(records)==len(jobs) and all(r["status"]=="PASS" for r in records),"branch batch failure")
                return records
            report["controls"]=[]
            for spec in STATES:
                report["controls"].extend(execute(spec,True))
            for spec in STATES:
                rows=execute(spec,False)
                report["scenarios"].append(summarize(spec,reference[spec["id"]][1],rows))
                F.dump(results/"summary.json",report)
            require(len(all_rows)==TOTAL,"incomplete experiment")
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
            if rc==0:
                compact={"schema":1,"experiment":"028B","source_archive_sha256":BASE_SHA,"archive_sha256":F.digest(target),
                         "archive_name":target.name,"task_commit":subprocess.check_output(["git","-C",str(HERE),"rev-parse","HEAD"],text=True).strip(),
                         "runs":report["total_runs"],"terminal_runs":report["terminal_runs"],"decisions":report["total_decisions"],"frames":report["total_frames"],
                         "original_data_unchanged":report["original_data_unchanged"],"continuation_seeds":list(CONTINUATION),
                         "control_count":len(report["controls"]),"states":report["scenarios"]}
                F.dump(root/"archives"/(target.name+".compact.json"),compact)
                print("COMPACT_REPORT="+str(root/"archives"/(target.name+".compact.json")),flush=True)
                if a.publish:
                    try:
                        publish_report(root,compact)
                    except Exception:
                        traceback.print_exc()
                        print("PUBLICATION_FAILED: local archive and compact report retained",flush=True)
                        rc=2
            print("RESULT",rc,flush=True)
        return rc

if __name__=="__main__":
    sys.exit(main())
