#!/usr/bin/env python3
"""028C: confirm fixed shortlisted root actions on fresh continuation draws."""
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
CONTINUATION=tuple(range(88101,88109))
CONT_POLICIES=("attack_first","retaliation_aware")
SHORTLIST={"S01":(501,519,752,753,773),"S02":(477,488,529,530,531),"S03":(463,471,510,511,512)}
CANDIDATE={"S01":519,"S02":531,"S03":463}
B_ARCHIVE="vcmi-028B-20261221T175439Z-1051649.tar.gz"
B_SHA="a0c1cf5ece332fb152b7689c13fade60b733f28b19399c7090337ff4cf871576"
TOTAL=len(STATES)+sum(map(len,SHORTLIST.values()))*len(CONTINUATION)*len(CONT_POLICIES)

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

def summarize(spec,reference,records):
    d=reference[2+2*(spec["step"]-1)]
    name=spec["id"]
    baseline=d["chosen"]
    candidate=CANDIDATE[name]
    selected=SHORTLIST[name]
    require(set(selected)<=set(d["legal_ids"]) and baseline in selected and candidate in selected,"shortlist legality")
    require(len(records)==len(selected)*len(CONTINUATION)*len(CONT_POLICIES),"unexpected rollout count")
    keyed={(r["action"],r["continuation_policy"],r["continuation_seed"]):r for r in records}
    expected={(a,p,s) for a in selected for p in CONT_POLICIES for s in CONTINUATION}
    require(len(keyed)==len(records) and set(keyed)==expected,"missing or duplicate rollout")
    summaries=[]
    for policy in CONT_POLICIES:
        actions=[]
        for a in selected:
            g=[keyed[a,policy,s] for s in CONTINUATION]
            base=[keyed[baseline,policy,s] for s in CONTINUATION]
            require(all(r["status"]=="PASS" and not r["control"] for r in g),"invalid rollout")
            term=[r for r in g if r["completion"]=="terminal"]
            pairs=[(r,q) for r,q in zip(g,base) if r["completion"]==q["completion"]=="terminal"]
            complete=len(term)==len(CONTINUATION)
            ed=[r["enemy_loss_pct"]-q["enemy_loss_pct"] for r,q in pairs]
            od=[r["own_loss_pct"]-q["own_loss_pct"] for r,q in pairs]
            actions.append({"action":a,"type":d["action_types"][str(a)],"terminal":len(term),"complete":complete,
                "enemy_mean_pct":statistics.mean(r["enemy_loss_pct"] for r in term) if complete else None,
                "own_mean_pct":statistics.mean(r["own_loss_pct"] for r in term) if complete else None,
                "wins":sum(r["win"] is True for r in term),"paired_count":len(pairs),
                "mean_enemy_diff_pct":statistics.mean(ed) if len(pairs)==len(CONTINUATION) else None,
                "mean_own_diff_pct":statistics.mean(od) if len(pairs)==len(CONTINUATION) else None,
                "enemy_better":sum(x>1e-9 for x in ed),"enemy_equal":sum(abs(x)<=1e-9 for x in ed),"enemy_worse":sum(x< -1e-9 for x in ed),
                "outcomes":[{"seed":r["continuation_seed"],"completion":r["completion"],"enemy_loss_pct":r["enemy_loss_pct"],"own_loss_pct":r["own_loss_pct"],"win":r["win"]} for r in g]})
        summaries.append({"continuation_policy":policy,"actions":actions})
    return {"id":name,"target":spec["target"],"seed":spec["seed"],"step":spec["step"],"state_sha256":spec["hash"],
            "baseline_action":baseline,"candidate_action":candidate,"legal_actions":len(d["legal_ids"]),
            "shortlist":list(selected),"continuations":summaries}

def publish_report(root,compact):
    repo="git@github.com:kakavan/VCMI-NeuralAI.git"
    branch="research-results"
    path="research/control/reports/028C/"+compact["archive_sha256"]+"/report.json"
    payload=json.dumps(compact,sort_keys=True,indent=2,allow_nan=False)+"\n"
    def git(cwd,*args):
        return subprocess.check_output(["git","-C",str(cwd),*args],text=True,timeout=180).strip()
    with tempfile.TemporaryDirectory(prefix="028C-publish-",dir=root/"data") as d:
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
            git(clone,"-c","user.name=VCMI Research Controller","-c","user.email=vcmi-research@users.noreply.github.com","commit","-m","028C: shortlisted root confirmation summary")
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
        run=root/"data/gym026"/("028C-"+time.strftime("%Y%m%dT%H%M%SZ",time.gmtime())+"-"+str(os.getpid()))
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
            source_b=root/"archives"/B_ARCHIVE
            require(F.digest(source_b)==B_SHA,"028B archive mismatch")
            with tarfile.open(source_b,"r:gz") as t:
                prior_b=json.load(t.extractfile("results/summary.json"))
            require(prior_b["pass"] and prior_b["original_data_unchanged"] and prior_b["total_runs"]==prior_b["terminal_runs"]==331,"028B reference failed")
            require({s["id"]:s["best_action"] for s in prior_b["scenarios"]}==CANDIDATE,"028B selected actions changed")
            report["028B_archive_sha256"]=B_SHA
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
                    require(set(SHORTLIST[name])<=set(d["legal_ids"]) and d["chosen"] in SHORTLIST[name],"shortlist mismatch")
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
                jobs=[(decision["chosen"],spec["seed"],"attack_first")] if control else [(act,seed,policy) for act in SHORTLIST[name] for policy in CONT_POLICIES for seed in CONTINUATION]
                stage=results/(name+("-control" if control else "-rollouts"))
                stage.mkdir()
                records=[]
                stop=threading.Event()
                def lane(slot_id):
                    slot=slots/f"slot-{slot_id}"
                    for act,seed,policy in jobs[slot_id::WIDTH]:
                        if stop.is_set(): break
                        case=stage/f"action-{act}-{policy}-seed-{seed}"
                        case.mkdir()
                        row={"state":name,"action":act,"continuation_seed":seed,"continuation_policy":policy,"control":control,"slot":slot_id,"status":"failed"}
                        try:
                            args=[sys.executable,"-X","faulthandler","-u",str(HERE/"028C-confirm-worker.py"),"--out",str(case/"battle"),
                                  "--seed",str(spec["seed"]),"--max-steps","500","--map",MAPS[0],"--opponent","StupidAI","--policy","attack_first",
                                  "--army-target",str(spec["target"]),"--reference",str(refpath/"trace.jsonl"),"--branch-step",str(spec["step"]),"--force-action",str(act),"--continuation-seed",str(seed),"--continuation-policy",policy]
                            if control: args.append("--control")
                            cmd=F.command(bwrap,data,slot,case,args)
                            row.update(L.invoke(cmd,F.env_for(case,binpath,gym),case/"process.log"))
                            require(row["returncode"]==0 and not row["timeout"] and not row["leftover_group"] and not row["forced_cleanup"] and not row["group_present_after_cleanup"],"worker failure")
                            row.update(verify(case/"battle",spec,rows,act,seed,policy,control))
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
                records.sort(key=lambda r:(r["action"],r["continuation_policy"],r["continuation_seed"]))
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
                compact={"schema":1,"experiment":"028C","source_archive_sha256":BASE_SHA,"confirmation_source_sha256":B_SHA,"archive_sha256":F.digest(target),
                         "archive_name":target.name,"task_commit":subprocess.check_output(["git","-C",str(HERE),"rev-parse","HEAD"],text=True).strip(),
                         "runs":report["total_runs"],"terminal_runs":report["terminal_runs"],"decisions":report["total_decisions"],"frames":report["total_frames"],
                         "original_data_unchanged":report["original_data_unchanged"],"continuation_seeds":list(CONTINUATION),"continuation_policies":list(CONT_POLICIES),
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
