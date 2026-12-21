#!/usr/bin/env python3
"""027B: legacy controls plus matched continuation-policy experiments."""
import argparse
import concurrent.futures
import fcntl
import hashlib
import importlib.util
import json
from pathlib import Path
import os
import shutil
import subprocess
import sys
import tarfile
import threading
import time
import traceback
import statistics
from rollout_policy027 import choose, POLICIES, SEEDS

HERE=Path(__file__).resolve().parent
SEED=271837
STEP=11
WIDTH=8
ARCHIVE="vcmi-027A1-20261221T150548Z-1004728.tar.gz"
ARCHIVE_SHA="54fb342ffeb6656b40f04d4ee21db49fea75595d27ae4e22ecd6d1912785b5a4"
BRANCH_HASH="e3906e1c0740c8c33f0418290dab92811fa30e2c0743a9ed2101bffd908d3e18"

def module(name,filename):
    spec=importlib.util.spec_from_file_location(name,HERE/filename)
    m=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m

F=module("parallel026","parallel-pilot.py")
C=module("checker026","batch-pilot.py")
require=F.require
L=module("lifecycle027","027A-lifecycle.py")

def fingerprint(rows):
    stable=[dict(x) for x in rows]
    stable[-1].pop("wall_seconds",None)
    stable[-1].pop("exit_strategy",None)
    return hashlib.sha256(json.dumps(stable,sort_keys=True,separators=(",",":")).encode()).hexdigest()

def validate_branch(path,reference,action,policy,policy_seed,legacy):
    result=C.check(path)
    require(result["seed"]==SEED,"wrong seed")
    rows=[json.loads(l) for l in (path/"trace.jsonl").read_text().splitlines()]
    pos=2+2*(STEP-1)
    require(len(rows)>pos+1 and rows[:pos]==reference[:pos],"prefix mismatch")
    expected=dict(reference[pos],chosen=action)
    require(rows[pos]==expected,"branch decision mismatch")
    obs=path/"branch-observation.json"
    require(F.digest(obs)==BRANCH_HASH,"saved observation hash mismatch")
    meta=json.loads((path/"branch-meta.json").read_text())
    require(meta["step"]==STEP and meta["action"]==action,"branch metadata mismatch")
    raw=json.loads((path/"result.json").read_text())
    if policy=="legacy":
        require(result["fingerprint"]==legacy[action],"legacy control mismatch")
    else:
        require(raw["continuation_policy"]==policy and raw["continuation_seed"]==policy_seed,"continuation metadata mismatch")
        for d in rows[pos+2:-1:2]:
            kind={int(k):v for k,v in d["action_types"].items()}
            require(d["chosen"]==choose(d["legal_ids"],kind,policy,policy_seed,d["step"]),"continuation policy mismatch")
    result.update(policy=policy,policy_seed=policy_seed)
    initial=rows[1]["players"]
    final=rows[-1]["players_final"]
    side={v["BATTLE_SIDE"]:v for v in initial}
    end={v["BATTLE_SIDE"]:v for v in final}
    # REL0 is permille of the global initial army value, not percent of own army.
    enemy_loss=side[1]["ARMY_VALUE_NOW_REL0"]-end[1]["ARMY_VALUE_NOW_REL0"]
    own_loss=side[0]["ARMY_VALUE_NOW_REL0"]-end[0]["ARMY_VALUE_NOW_REL0"]
    result.update(action=action,action_type=expected["action_types"][str(action)],
                  terminal_enemy_value_loss_permille_global=enemy_loss if result["completion"]=="terminal" else None,
                  terminal_own_value_loss_permille_global=own_loss if result["completion"]=="terminal" else None,
                  action_description=meta["action_descriptions"][str(action)])
    return result

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--root",type=Path,required=True)
    a=p.parse_args()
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
        run=root/"data/gym026"/("027B-"+time.strftime("%Y%m%dT%H%M%SZ",time.gmtime())+"-"+str(os.getpid()))
        results=run/"results"
        results.mkdir(parents=True,exist_ok=False)
        slots=run/"private-data"
        slots.mkdir()
        report={"lifecycle":"bounded_2s_group_drain","stage":"preflight","pass":False,"seed":SEED,"branch_step":STEP,"workers":WIDTH,"native_shutdown_fixed":False}
        before=None
        rc=1
        os.chdir(gym)
        try:
            src=root/"archives"/ARCHIVE
            require(F.digest(src)==ARCHIVE_SHA,"reference archive hash mismatch")
            reference_path=results/"reference.jsonl"
            with tarfile.open(src,"r:gz") as t:
                reference_path.write_bytes(t.extractfile("results/reference.jsonl").read())
                prior=json.load(t.extractfile("results/summary.json"))
            reference=[json.loads(l) for l in reference_path.read_text().splitlines()]
            control=reference[2+2*(STEP-1)]
            ids=control["legal_ids"]
            require(prior["pass"] and control["sha256"]==BRANCH_HASH and len(ids)==len(set(ids))==25,"wrong reference")
            require(set(control["action_types"].values())=={0,1,2,3,4},"action coverage")
            require(prior["verified_runs"]==50 and prior["matching_actions"]==25 and prior["terminal_runs"]==50,"027A1 incomplete")
            legacy={}
            for i in ids:
                group=[r for r in prior["runs"] if r["action"]==i and r["status"]=="PASS"]
                require(len(group)==2 and len({r["fingerprint"] for r in group})==1,"legacy pair mismatch")
                legacy[i]=group[0]["fingerprint"]
            expected=legacy[control["chosen"]]
            require(fingerprint(reference)==expected,"reference fingerprint mismatch")
            report.update(reference_fingerprint=expected,control_action=control["chosen"],branch_hash=BRANCH_HASH,planned_runs=len(ids)*(1+len(POLICIES)*len(SEEDS)))
            bwrap=shutil.which("bwrap")
            require(bwrap is not None,"bubblewrap missing")
            before=F.inventory(data)
            F.dump(results/"original-before.json",before)
            size=sum(x.get("size",0) for x in before.values())
            require(shutil.disk_usage(run).free>size*WIDTH+2*1024**3,"insufficient disk headroom")
            for i in range(WIDTH):
                subprocess.run(["cp","-a","--reflink=auto",str(data),str(slots/f"slot-{i}")],check=True)
            # Same isolation mechanism as validated 026F; check all eight slots.
            probe=results/"namespace-probe"
            probe.mkdir()
            marker=".vcmi027a-probe-"+str(os.getpid())
            require(not (data/marker).exists(),"marker collision")
            for i in range(WIDTH):
                slot=slots/f"slot-{i}"
                cmd=F.command(bwrap,data,slot,probe,[sys.executable,"-c","from pathlib import Path; import sys; Path(sys.argv[1]).write_text(sys.argv[2])",str(data/marker),str(i)])
                check=L.invoke(cmd,F.env_for(probe,binpath,gym),probe/f"probe-{i}.log",30)
                require(check["returncode"]==0 and not check["timeout"] and not check["leftover_group"] and not check["forced_cleanup"],"namespace probe failed")
                require(not (data/marker).exists(),"original data modified")
            for i in range(WIDTH):
                marker_path=slots/f"slot-{i}"/marker
                require(marker_path.read_text()==str(i),"private slot mismatch")
                marker_path.unlink()
            report["stage"]="branches"
            records=[]
            started=time.monotonic()
            stop=threading.Event()
            guard=threading.Lock()
            jobs=[("legacy",0,i) for i in sorted(ids)]+[(p,s,i) for p in POLICIES for s in SEEDS for i in sorted(ids)]
            total=len(jobs)
            def lane(slot_id):
                slot=slots/f"slot-{slot_id}"
                for policy,policy_seed,action in jobs[slot_id::WIDTH]:
                    if stop.is_set(): break
                    case=results/f"{policy}-{policy_seed}-action-{action}"
                    case.mkdir()
                    row={"policy":policy,"policy_seed":policy_seed,"action":action,"slot":slot_id,"status":"failed"}
                    try:
                        cmd=F.command(bwrap,data,slot,case,[sys.executable,"-X","faulthandler","-u",str(HERE/"027B-rollout-worker.py"),"--out",str(case/"battle"),"--seed",str(SEED),"--max-steps","500","--reference",str(reference_path),"--force-action",str(action),"--policy",policy,"--policy-seed",str(policy_seed)])
                        row.update(L.invoke(cmd,F.env_for(case,binpath,gym),case/"process.log"))
                        require(row["returncode"]==0 and not row["timeout"] and not row["leftover_group"] and not row["forced_cleanup"],"worker failure")
                        row.update(validate_branch(case/"battle",reference,action,policy,policy_seed,legacy))
                        require(json.loads((case/"battle/result.json").read_text()).get("exit_strategy")=="process_boundary","exit strategy")
                        row["status"]="PASS"
                    except Exception as e:
                        row["error"]=str(e)
                        stop.set()
                    F.dump(case/"supervisor.json",row)
                    with guard:
                        records.append(row)
                        done=len(records)
                        elapsed=time.monotonic()-started
                        F.dump(results/"progress.json",{"attempted":done,"runs":records})
                        print(f"PROGRESS {done}/{total} action={action} policy={policy} seed={policy_seed} {row['status']} ETA~{elapsed/done*(total-done):.1f}s",flush=True)
            with concurrent.futures.ThreadPoolExecutor(max_workers=WIDTH) as pool:
                for future in [pool.submit(lane,i) for i in range(WIDTH)]:
                    future.result()
            report["runs"]=sorted(records,key=lambda r:(r["policy"],r["policy_seed"],r["action"]))
            report["elapsed_seconds"]=time.monotonic()-started
            good=[r for r in records if r["status"]=="PASS"]
            controls=[r for r in good if r["policy"]=="legacy"]
            report.update(attempted=len(records),verified_runs=len(good),legacy_controls=len(controls),
                          terminal_runs=sum(r["completion"]=="terminal" for r in good))
            # Per-policy estimates, never pool distinct policies or count truncations as losses.
            ranking={}
            for policy in POLICIES:
                items=[]
                for action in ids:
                    g=[r for r in good if r["policy"]==policy and r["action"]==action]
                    term=[r for r in g if r["completion"]=="terminal"]
                    complete=len(g)==len(term)==len(SEEDS) and {r["policy_seed"] for r in g}==set(SEEDS)
                    losses=[r["terminal_enemy_value_loss_permille_global"] for r in term]
                    own=[r["terminal_own_value_loss_permille_global"] for r in term]
                    items.append(dict(action=action,action_type=control["action_types"][str(action)],
                                      attempted=len(g),terminal=len(term),rankable=complete,
                                      enemy_loss_mean=statistics.mean(losses) if complete else None,
                                      enemy_loss_min=min(losses) if complete else None,
                                      enemy_loss_max=max(losses) if complete else None,
                                      own_loss_mean=statistics.mean(own) if complete else None,
                                      wins=sum(r["win"] is True for r in term)))
                items.sort(key=lambda r:(not r["rankable"],-(r["enemy_loss_mean"] or 0),r["own_loss_mean"] or 0,r["action"]))
                ranking[policy]=items
            F.dump(results/"ranking.json",ranking)
            report["ranking"]=ranking
            require(len(good)==total and len(controls)==len(ids) and len({(r["policy"],r["policy_seed"],r["action"]) for r in good})==total,"incomplete rollout coverage")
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
            print("SUMMARY",json.dumps({k:v for k,v in report.items() if k not in ("runs","ranking")}),flush=True)
            print("REPORT_ARCHIVE="+str(target),flush=True)
            print(F.digest(target),target,flush=True)
            print("RESULT",rc,flush=True)
        return rc

if __name__=="__main__":
    sys.exit(main())
