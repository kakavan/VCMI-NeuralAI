#!/usr/bin/env python3
"""027C1: paired native random-army trials; preserve 027C evidence."""
import argparse
import concurrent.futures
import fcntl
import gzip
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import shutil
import statistics
import subprocess
import sys
import tarfile
import threading
import time
import traceback
from opening_policy027 import choose, POLICIES

HERE=Path(__file__).resolve().parent
WIDTH=8
MAPS=("gym/ml-mini.vmap",)
TARGETS=(30000,100000)
TOTAL=72
OPPONENTS=("StupidAI","BattleAI")
SEEDS=tuple(range(272001,272009))
CONTROL_SEEDS=tuple(range(271829,271837))
BASE_ARCHIVE="vcmi-027C-20261221T151915Z-1025654.tar.gz"
BASE_SHA="2e226f6bb91427b911199386aa8316a8e0ffda032907176e31a57e12c4448791"

def module(name,filename):
    spec=importlib.util.spec_from_file_location(name,HERE/filename)
    m=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m

F=module("parallel026","parallel-pilot.py")
C=module("checker026","batch-pilot.py")
L=module("lifecycle027","027A-lifecycle.py")
require=F.require

def inspect_frames(path,rows):
    # Every actual graph must hash to its corresponding stored observation.
    expected=[rows[1]["sha256"]]+[t["sha256"] for t in rows[3:-1:2]]
    decisions=rows[2:-1:2]
    with gzip.open(path/"observations.jsonl.gz","rb") as f:
        for i,digest in enumerate(expected):
            line=f.readline()
            require(bool(line) and line.endswith(b"\n"),"truncated observation")
            payload=line[:-1]
            require(hashlib.sha256(payload).hexdigest()==digest,"observation hash mismatch")
            obs=json.loads(payload)
            require({"Global","Player","Unit","Hex","Action"}<=set(obs["nodes"]),"schema mismatch")
            if i<len(decisions):
                d=decisions[i]
                require(obs["active_action_ids"]==d["legal_ids"],"observation legal list mismatch")
                require(all(type(j) is int and 0<=j<len(obs["nodes"]["Action"]) for j in d["legal_ids"]),"action index mismatch")
        require(not f.read(1),"extra observation frame")
    return len(expected)

def validate(path,mapname,opponent,policy,seed,controls,target):
    row=C.check(path)
    rows=[json.loads(line) for line in (path/"trace.jsonl").read_text().splitlines()]
    result=json.loads((path/"result.json").read_text())
    start=rows[0]
    require(start["map"]==mapname and start["opponent"]==opponent and start["role"]=="attacker" and row["seed"]==seed,"case metadata")
    require(result["exit_strategy"]=="process_boundary","wrong exit strategy")
    require(start["policy"]==("uniform_active_action" if policy=="legacy" else policy),"policy metadata")
    if target:
        require(start.get("army_config")==dict(random_armies=True,random_army_value_min=target,random_army_value_max=target,random_army_target_var=20),"army configuration mismatch")
    else:
        require("army_config" not in start,"legacy configuration changed")
    row["army_target"]=target
    if policy=="legacy":
        require(row["completion"]=="terminal" and row["fingerprint"]==controls[seed],"legacy control changed")
    else:
        for d in rows[2:-1:2]:
            kind={int(k):v for k,v in d["action_types"].items()}
            require(d["chosen"]==choose(d["legal_ids"],kind,policy,seed,d["step"]),"policy action mismatch")
    row["frames"]=inspect_frames(path,rows)
    ini={v["BATTLE_SIDE"]:v["ARMY_VALUE_NOW_REL0"] for v in rows[1]["players"]}
    end={v["BATTLE_SIDE"]:v["ARMY_VALUE_NOW_REL0"] for v in result["players_final"]}
    require(set(ini)==set(end)=={0,1} and min(ini.values())>0,"invalid initial army values")
    terminal=row["completion"]=="terminal"
    row.update(map=mapname,opponent=opponent,policy=policy,initial_own_value=ini[0],initial_enemy_value=ini[1],
               enemy_loss_pct=100*(ini[1]-end[1])/ini[1] if terminal else None,
               own_loss_pct=100*(ini[0]-end[0])/ini[0] if terminal else None)
    return row

def compare_pairs(records):
    pairs=[]
    for seed in SEEDS:
        a=[r for r in records if r["seed"]==seed and r["policy"]=="uniform"]
        b=[r for r in records if r["seed"]==seed and r["policy"]=="attack_first"]
        if len(a)!=1 or len(b)!=1 or a[0]["status"]!="PASS" or b[0]["status"]!="PASS":
            continue
        a,b=a[0],b[0]
        require(a["initial"]==b["initial"],"paired initial observations differ")
        require(a["initial_own_value"]==b["initial_own_value"] and a["initial_enemy_value"]==b["initial_enemy_value"],"paired army values differ")
        terminal=a["completion"]==b["completion"]=="terminal"
        pairs.append(dict(seed=seed,initial=a["initial"],both_terminal=terminal,
                          enemy_diff_pct=b["enemy_loss_pct"]-a["enemy_loss_pct"] if terminal else None,
                          own_diff_pct=b["own_loss_pct"]-a["own_loss_pct"] if terminal else None,
                          uniform_win=a["win"],attack_first_win=b["win"]))
    return pairs

def summarize(records,pairs):
    stats={}
    for policy in POLICIES:
        group=[r for r in records if r["status"]=="PASS" and r["policy"]==policy]
        term=[r for r in group if r["completion"]=="terminal"]
        stats[policy]=dict(verified=len(group),terminal=len(term),truncated=len(group)-len(term),
                           wins=sum(r["win"] is True for r in term),
                           enemy_loss_mean_pct=statistics.mean(r["enemy_loss_pct"] for r in term) if term else None,
                           own_loss_mean_pct=statistics.mean(r["own_loss_pct"] for r in term) if term else None)
    diff=[p["enemy_diff_pct"] for p in pairs if p["both_terminal"]]
    return dict(policies=stats,pairs=len(pairs),terminal_pairs=len(diff),
                distinct_initial=len({p["initial"] for p in pairs}),
                better=sum(x>1e-9 for x in diff),equal=sum(abs(x)<=1e-9 for x in diff),
                worse=sum(x<-1e-9 for x in diff),mean_paired_enemy_diff_pct=statistics.mean(diff) if diff else None)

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
    require(F.digest(binpath/"libmlclient.so")=="9cfc966e21b7e8dff29b4258f2fc178bb28dd8b278575cbdaa170fc30dceba93","engine changed")
    with (lab/"026C.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        run=root/"data/gym026"/("027C1-"+time.strftime("%Y%m%dT%H%M%SZ",time.gmtime())+"-"+str(os.getpid()))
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
            with tarfile.open(src,"r:gz") as t:
                prior=json.load(t.extractfile("results/summary.json"))
            require(not prior["pass"] and prior["original_data_unchanged"] and len(prior["controls"])==8 and all(r["status"]=="PASS" for r in prior["controls"]),"027C control archive invalid")
            controls={r["seed"]:r["fingerprint"] for r in prior["controls"] if r["seed"] in CONTROL_SEEDS}
            report["prior_archive_sha256"]=BASE_SHA
            require(set(controls)==set(CONTROL_SEEDS),"missing baseline controls")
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
            report["stage"]="controls"
            all_rows=[]
            started=time.monotonic()
            guard=threading.Lock()
            def execute(label,mapname,opponent,jobs,target):
                stage=results/label
                stage.mkdir()
                records=[]
                stop=threading.Event()
                def lane(slot_id):
                    slot=slots/f"slot-{slot_id}"
                    for policy,seed in jobs[slot_id::WIDTH]:
                        if stop.is_set(): break
                        case=stage/f"{policy}-{seed}"
                        case.mkdir()
                        row={"scenario":label,"map":mapname,"opponent":opponent,"policy":policy,"seed":seed,"slot":slot_id,"status":"failed"}
                        try:
                            cmd=F.command(bwrap,data,slot,case,[sys.executable,"-X","faulthandler","-u",str(HERE/"027C1-random-worker.py"),
                                "--out",str(case/"battle"),"--seed",str(seed),"--max-steps","500","--map",mapname,"--opponent",opponent,"--policy",policy,"--army-target",str(target)])
                            row.update(L.invoke(cmd,F.env_for(case,binpath,gym),case/"process.log"))
                            require(row["returncode"]==0 and not row["timeout"] and not row["leftover_group"] and not row["forced_cleanup"],"worker failure")
                            row.update(validate(case/"battle",mapname,opponent,policy,seed,controls,target))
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
                            print(f"PROGRESS {len(all_rows)}/{TOTAL} {label} {policy} seed={seed} {row['status']} ETA~{elapsed/len(all_rows)*(TOTAL-len(all_rows)):.1f}s",flush=True)
                with concurrent.futures.ThreadPoolExecutor(max_workers=WIDTH) as pool:
                    for future in [pool.submit(lane,i) for i in range(WIDTH)]:
                        future.result()
                records.sort(key=lambda r:(r["seed"],r["policy"]))
                F.dump(stage/"runs.json",records)
                return records
            control=execute("legacy-controls",MAPS[0],"StupidAI",[("legacy",s) for s in CONTROL_SEEDS],0)
            report["controls"]=control
            require(len(control)==8 and all(r["status"]=="PASS" for r in control),"legacy control failed")
            report["stage"]="transfer"
            mapname=MAPS[0]
            for target in TARGETS:
                for opponent in OPPONENTS:
                    label=f"random-{target}-{opponent}"
                    # Each pair uses the same engine seed, map, role and opponent.
                    jobs=[(policy,seed) for seed in SEEDS for policy in POLICIES]
                    # One paired smoke test before launching the other fourteen jobs.
                    records=execute(label+"-probe",mapname,opponent,jobs[:2],target)
                    row={"scenario":label,"map":mapname,"army_target":target,"opponent":opponent,"runs":records}
                    report["scenarios"].append(row)
                    require(len(records)==2 and all(r["status"]=="PASS" for r in records),"random-army probe failed")
                    require(len(compare_pairs(records))==1,"probe pair mismatch")
                    records.extend(execute(label+"-main",mapname,opponent,jobs[2:],target))
                    require(len(records)==16 and all(r["status"]=="PASS" for r in records),"scenario worker failure")
                    pairs=compare_pairs(records)
                    require(len(pairs)==8,"incomplete pair coverage")
                    require(len({p["initial"] for p in pairs})>1,"random army diversity not demonstrated")
                    row.update(summarize(records,pairs),pair_results=pairs)
                    F.dump(results/"summary.json",report)
            report["total_runs"]=len(all_rows)
            report["total_decisions"]=sum(r["steps"] for r in all_rows)
            report["total_frames"]=sum(r["frames"] for r in all_rows)
            report["total_pairs"]=sum(r["pairs"] for r in report["scenarios"])
            report["distinct_initial_observations"]=len({p["initial"] for r in report["scenarios"] for p in r["pair_results"]})
            report["all_terminal"]=all(r["completion"]=="terminal" for r in all_rows)
            require(len(all_rows)==TOTAL and report["total_pairs"]==32,"incomplete experiment")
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
            print("RESULT",rc,flush=True)
        return rc

if __name__=="__main__":
    sys.exit(main())
