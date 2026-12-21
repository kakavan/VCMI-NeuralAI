#!/usr/bin/env python3
"""027C2: fixed repeatability diagnosis, no retries or discarded outcomes."""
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
from rng_settings027 import read_config, enable_rng
from opening_policy027 import choose, POLICIES

HERE=Path(__file__).resolve().parent
WIDTH=8
MAPS=("gym/ml-mini.vmap",)
TARGETS=(30000,100000)
TOTAL=20
DIAG_SEEDS=(272006,)
WIDTHS=(1,)
DIAG_ARCHIVE="vcmi-027C2-20261221T162056Z-1036243.tar.gz"
DIAG_SHA="4fef8d62c11004abf13834f53000f386e740c2bbadb1378058ed3da399d8a635"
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
        run=root/"data/gym026"/("027C31-"+time.strftime("%Y%m%dT%H%M%SZ",time.gmtime())+"-"+str(os.getpid()))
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
            diag_src=root/"archives"/DIAG_ARCHIVE
            require(F.digest(diag_src)==DIAG_SHA,"027C1 archive mismatch")
            with tarfile.open(diag_src,"r:gz") as t:
                diag=json.load(t.extractfile("results/summary.json"))
            require(diag["original_data_unchanged"] and diag["pass"] and not diag["repeatability_new"],"unexpected diagnostic reference")
            reference=[r for s in diag["scenarios"] for r in s["runs"] if r["seed"] in DIAG_SEEDS]
            require(len(reference)==16 and all(r["status"]=="PASS" for r in reference),"missing diagnostic references")
            report["diagnostic_reference"]=reference
            report["diagnostic_reference_sha256"]=DIAG_SHA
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
            def execute(label,mapname,opponent,jobs,target,width):
                stage=results/label
                stage.mkdir()
                records=[]
                stop=threading.Event()
                def lane(slot_id):
                    slot=slots/f"slot-{slot_id}"
                    for repeat,policy,seed in jobs[slot_id::width]:
                        if stop.is_set(): break
                        case=stage/f"rep-{repeat}-{policy}-{seed}"
                        case.mkdir()
                        row={"scenario":label,"map":mapname,"opponent":opponent,"policy":policy,"seed":seed,"slot":slot_id,"repeat":repeat,"width":width,"status":"failed"}
                        try:
                            native=slot/"VCMI_Client_log.txt"
                            if policy!="legacy":
                                settings=slot/"config/settings.json"
                                local=read_config(settings.read_text())
                                template=read_config((vc/"ML/configs/settings.json").read_text())
                                F.dump(case/"logging-before.json",local.get("logging"))
                                updated=enable_rng(local,template)
                                # Replace only the isolated user settings file; keep original untouched.
                                settings.write_text(json.dumps(updated,indent=2)+"\n")
                                F.dump(case/"logging-after.json",updated["logging"])
                                if native.exists():
                                    require(native.is_file() and not native.is_symlink(),"unexpected native log")
                                    native.unlink()
                            script="027C1-random-worker.py" if policy=="legacy" else "027C3-native-worker.py"
                            args=[sys.executable,"-X","faulthandler","-u",str(HERE/script),
                                "--out",str(case/"battle"),"--seed",str(seed),"--max-steps","500","--map",mapname,"--opponent",opponent,"--policy",policy,"--army-target",str(target)]
                            if policy!="legacy":
                                args+=["--native-log",str(data/"VCMI_Client_log.txt")]
                            cmd=F.command(bwrap,data,slot,case,args)
                            row.update(L.invoke(cmd,F.env_for(case,binpath,gym),case/"process.log"))
                            require(row["returncode"]==0 and not row["timeout"] and not row["leftover_group"] and not row["forced_cleanup"],"worker failure")
                            row.update(validate(case/"battle",mapname,opponent,policy,seed,controls,target))
                            if policy!="legacy":
                                prefix=case/"battle/native-before-first-action.log"
                                require(prefix.is_file() and prefix.stat().st_size>0,"missing native prefix log")
                                require(native.is_file(),"missing native full log")
                                raw=prefix.read_text(errors="replace")
                                row["native_prefix_bytes"]=prefix.stat().st_size
                                row["rng_seed_lines"]=[line for line in raw.splitlines() if "CRandomGenerator::setSeed" in line][:100]
                                row["rng_trace_present"]=bool(row["rng_seed_lines"] or "CRandomGenerator::next" in raw)
                                with gzip.open(case/"native-full.log.gz","wb",compresslevel=3) as out:
                                    with native.open("rb") as src: shutil.copyfileobj(src,out)
                                # No draws before the first turn can be legitimate; retain evidence.
                                row["rng_logging_observed"]=row["rng_trace_present"] or "CRandomGenerator::next" in native.read_text(errors="replace")
                                row["rng_logger_declared_trace"]=any("rng => trace" in line.lower() for line in raw.splitlines())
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
                with concurrent.futures.ThreadPoolExecutor(max_workers=width) as pool:
                    for future in [pool.submit(lane,i) for i in range(width)]:
                        future.result()
                records.sort(key=lambda r:(r["seed"],r["policy"],r["repeat"]))
                F.dump(stage/"runs.json",records)
                return records
            control=execute("legacy-controls",MAPS[0],"StupidAI",[(1,"legacy",s) for s in CONTROL_SEEDS],0,WIDTH)
            report["controls"]=control
            require(len(control)==8 and all(r["status"]=="PASS" for r in control),"legacy control failed")
            report["stage"]="native-trace"
            report["diagnostic_scope"]="one problematic seed, two opponents, three repeats per policy, sequential"
            mapname=MAPS[0]
            jobs=[(rep,policy,seed) for rep in (1,2,3) for seed in DIAG_SEEDS for policy in POLICIES]
            for width in WIDTHS:
                for opponent in OPPONENTS:
                    label=f"width-{width}-{opponent}"
                    records=execute(label,mapname,opponent,jobs,100000,width)
                    row={"scenario":label,"width":width,"opponent":opponent,"runs":records}
                    report["scenarios"].append(row)
                    require(len(records)==6 and all(r["status"]=="PASS" for r in records),"diagnostic worker failure")
                    F.dump(results/"summary.json",report)
            diagnostic=[r for r in all_rows if r["policy"]!="legacy"]
            groups=[]
            for opponent in OPPONENTS:
                for seed in DIAG_SEEDS:
                    g=[r for r in diagnostic if r["opponent"]==opponent and r["seed"]==seed]
                    old=[r for r in reference if r["opponent"]==opponent and r["seed"]==seed]
                    require(len(g)==6 and len(old)==8,"incomplete diagnostic group")
                    by_policy={}
                    for policy in POLICIES:
                        q=[r for r in g if r["policy"]==policy]
                        by_policy[policy]=dict(
                            fingerprints=sorted({r["fingerprint"] for r in q}),
                            initial_hashes=sorted({r["initial"] for r in q}),
                            by_width={str(w):sorted({r["initial"] for r in q if r["width"]==w}) for w in WIDTHS})
                    groups.append(dict(opponent=opponent,seed=seed,
                        initial_variants=sorted({r["initial"] for r in g}),
                        initial_variants_including_prior=sorted({r["initial"] for r in g+old}),
                        initial_values=sorted({(r["initial_own_value"],r["initial_enemy_value"]) for r in g+old}),
                        by_policy=by_policy))
            report["groups"]=groups
            report["total_runs"]=len(all_rows)
            report["total_decisions"]=sum(r["steps"] for r in all_rows)
            report["total_frames"]=sum(r["frames"] for r in all_rows)
            report["all_terminal"]=all(r["completion"]=="terminal" for r in all_rows)
            report["rng_trace_runs"]=sum(r.get("rng_logging_observed",False) for r in diagnostic)
            report["rng_logger_declared_trace_runs"]=sum(r.get("rng_logger_declared_trace",False) for r in diagnostic)
            report["rng_evidence_present"]=report["rng_trace_runs"]>0
            report["repeatability_new"]=all(len(x["initial_variants"])==1 and all(len(p["fingerprints"])==1 for p in x["by_policy"].values()) for x in groups)
            report["repeatability_including_prior"]=all(len(x["initial_variants_including_prior"])==1 for x in groups)
            require(len(all_rows)==TOTAL and len(diagnostic)==12,"incomplete diagnostic")
            # A diagnostic can execute successfully even if it confirms nondeterminism.
            # Do not present technical PASS as reproducibility PASS.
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
