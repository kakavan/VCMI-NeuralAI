#!/usr/bin/env python3
"""NIGHT031B: replay all 14 recorded mismatch seeds, width 1 and 8; no labels."""
import argparse
import concurrent.futures
import fcntl
import importlib.util
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
from canonical031 import SCHEME,normalize,verify_stream,stable,normalized_archive_trace
from night031_edge_audit import frame,inspect
from night_quarantine_r2_029 import checked_mismatch
from night_control029 import verify_control
from lesson_maps029 import BASE_SHA,private_map_dir
HERE=Path(__file__).resolve().parent
SEEDS=(2900022,2900070,2900075,2900110,2900125,2900161,2900165,2900176,2900178,2900191,2900192,2900214,2900259,2900263)

def module(name,filename):
    spec=importlib.util.spec_from_file_location(name,HERE/filename)
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
D=module("dataset031b","028D1-dataset-pilot.py")
F,A,L=D.F,D.A,D.L
require=F.require

def dump(path,obj):
    tmp=path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj,sort_keys=True,indent=2,allow_nan=False)+"\n")
    tmp.replace(path)

def diff(a,b,path="$"):
    if type(a) is type(b) and isinstance(a,dict):
        for k in sorted(a.keys()|b.keys()):
            if k not in a or k not in b:yield [path+"."+k,"missing" if k not in a else "present","missing" if k not in b else "present"]
            else:yield from diff(a[k],b[k],path+"."+k)
    elif type(a) is type(b) and isinstance(a,list):
        if len(a)!=len(b):yield [path+".length",len(a),len(b)]
        for i,(x,y) in enumerate(zip(a,b)):yield from diff(x,y,f"{path}[{i}]")
    elif type(a) is not type(b) or a!=b:yield [path,str(a)[:96],str(b)[:96]]

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--root",type=Path,required=True)
    p.add_argument("--reserve-gib",type=int,default=100)
    a=p.parse_args()
    require(a.reserve_gib>=20,"reserve too small")
    root=a.root.resolve();lab=root/"programs/vcmi-gym026";gym=lab/"src";vc=gym/"vcmi";binpath=vc/"rel/bin";data=(binpath/"data").resolve()
    require(data==vc/"data","data path")
    require(Path(sys.prefix).resolve()==(lab/"venv313").resolve(),"engine venv")
    for path,ref in ((gym,"9cdfe841ba9aa6f72a9508ec0c2eafff97efd99b"),(vc,"d5b2e438f2096acf8d9a23002c5e41459c1419ad")):
        require(subprocess.check_output(["git","-C",str(path),"rev-parse","HEAD"],text=True).strip()==ref,"source pin")
    require(F.digest(binpath/"libmlclient.so")=="9cfc966e21b7e8dff29b4258f2fc178bb28dd8b278575cbdaa170fc30dceba93","engine pin")
    source=gym/"maps/gym/ml-mini.vmap";require(F.digest(source)==BASE_SHA,"base map")
    bwrap=shutil.which("bwrap");require(bwrap is not None,"bubblewrap missing")
    reserve=a.reserve_gib*1024**3
    base=root/"data/night029"
    def gate():
        require(not (base/"STOP").exists(),"STOP exists")
        require(shutil.disk_usage(base).free>=reserve,"disk reserve reached")
    with (lab/"026C.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);gate()
        out=root/"data/gym026"/("031B-"+time.strftime("%Y%m%dT%H%M%SZ",time.gmtime())+"-"+str(__import__("os").getpid()))
        out.mkdir(parents=True,exist_ok=False)
        print("SESSION",out,flush=True)
        original=F.inventory(data)
        dump(out/"original-before.json",original)
        cases={}
        for path in sorted(base.glob("*/batch-*/seed-*/lane.json")):
            lane=json.loads(path.read_text())
            if lane["seed"] not in SEEDS or lane["status"]!="quarantined":continue
            seed=lane["seed"];require(seed not in cases,"duplicate archived seed")
            saved=path.parent
            found=[]
            for sup in sorted(saved.glob("*/supervisor.json")):
                row=json.loads(sup.read_text())
                if row["status"]=="QUARANTINED":found.append((sup.parent,row["diagnostic"]))
            require(len(found)==1,"missing/duplicate diagnostic")
            job,diag=found[0]
            info=inspect(saved,job,diag)
            idx=info["frame"]
            ha,oa=frame(saved/"baseline"/"battle",idx)
            hb,ob=frame(job/"battle",idx)
            from night031_edge_audit import canonical
            na,nb=normalize(canonical(oa).encode()),normalize(canonical(ob).encode())
            eq=na==nb
            require(eq==(seed!=2900214),"unexpected historical normalization classification")
            changes=list(diff(json.loads(na),json.loads(nb)))
            report={"seed":seed,"job":job.name,"frame":idx,"equal_after_normalization":eq,"remaining_differences":len(changes),"sample":changes[:20]}
            # For full controls verify the complete original traces, not just first mismatch.
            archived=saved/"baseline"/"battle"
            old=A.validate(archived,"gym/ml-mini.vmap","StupidAI","attack_first",seed,{},lane["target"])
            reference=normalized_archive_trace(archived)
            if diag["category"]=="full_control_mismatch":
                A.validate(job/"battle","gym/ml-mini.vmap","StupidAI","attack_first",seed,{},lane["target"])
                report["full_saved_control_equal"]=stable(reference)==stable(normalized_archive_trace(job/"battle"))
            cases[seed]={"seed":seed,"target":lane["target"],"step":diag["branch_step"],"job":job.name,"reference":reference,"historical":report}
            print("HISTORICAL",json.dumps(report,ensure_ascii=False),flush=True)
        require(set(cases)==set(SEEDS),"not all 14 historical cases available")
        dump(out/"historical.json",[c["historical"] for c in cases.values()])
        require(shutil.disk_usage(base).free>reserve+sum(v.get("size",0) for v in original.values())*8,"private copy disk")
        slots=[]
        for i in range(8):
            gate();slot=out/f"private-{i}"
            subprocess.run(["cp","-a","--reflink=auto",str(data),str(slot)],check=True)
            shutil.copy2(source,private_map_dir(slot)/"ml-mini.vmap")
            probe=out/f"probe-{i}";probe.mkdir()
            marker=".night031b-"+out.name
            require(not (data/marker).exists(),"probe collision")
            cmd=F.command(bwrap,data,slot,probe,[sys.executable,"-c","from pathlib import Path;import sys;Path(sys.argv[1]).write_text('private')",str(data/marker)])
            st=L.invoke(cmd,F.env_for(probe,binpath,gym),probe/"process.log",30)
            require(st["returncode"]==0 and not any(st[k] for k in ("timeout","leftover_group","forced_cleanup","group_present_after_cleanup")),"namespace probe")
            require(not (data/marker).exists() and (slot/marker).read_text()=="private","namespace isolation")
            (slot/marker).unlink();slots.append(slot)
        require(F.inventory(data)==original,"original data changed")
        import os
        os.chdir(gym)
        allrows=[]
        for width in (1,8):
            folder=out/f"width-{width}";folder.mkdir()
            def lane(seed,slot):
                c=cases[seed];dest=folder/f"seed-{seed}";dest.mkdir()
                args=["--seed",str(seed),"--max-steps","500","--map","gym/ml-mini.vmap","--opponent","StupidAI","--policy","attack_first","--army-target",str(c["target"])]
                def run(tag,worker,extra,validator,reference=None):
                    gate()
                    case=dest/tag;case.mkdir()
                    cmd=F.command(bwrap,data,slot,case,[sys.executable,"-u",str(HERE/worker),"--out",str(case/"battle"),*args,*extra])
                    st=L.invoke(cmd,F.env_for(case,binpath,gym),case/"process.log")
                    battle=case/"battle"
                    diag=checked_mismatch(st,battle,reference,c["step"]) if reference is not None else None
                    if diag is not None:
                        raw=verify_stream(battle,diag)
                        row=dict(st,status="QUARANTINED",diagnostic=diag,canonical_evidence=raw)
                    else:
                        require(st["returncode"]==0 and not any(st[k] for k in ("timeout","leftover_group","forced_cleanup","group_present_after_cleanup")),"worker/lifecycle failure")
                        raw=verify_stream(battle)
                        checked,diag=validator(battle)
                        row=dict(st,status="QUARANTINED" if diag else "PASS",canonical_evidence=raw)
                        if diag:row["diagnostic"]=diag
                        else:row.update(checked)
                    dump(case/"supervisor.json",row)
                    return row
                base_row=run("baseline","031B-baseline-worker.py",[],lambda p:(A.validate(p,"gym/ml-mini.vmap","StupidAI","attack_first",seed,{},c["target"]),None))
                refpath=dest/"baseline"/"battle"/"trace.jsonl"
                ref=[json.loads(l) for l in refpath.read_text().splitlines()]
                same=stable(ref)==stable(c["reference"])
                result={"width":width,"seed":seed,"old_baseline_equal":same,"baseline":base_row,"control":None,"failed_job_replay":None}
                if not same:
                    result["baseline_diff_sample"]=list(diff(json.loads(stable(c["reference"])),json.loads(stable(ref))))[:12]
                else:
                    d=ref[2+2*(c["step"]-1)]
                    spec={"step":c["step"],"seed":seed,"target":c["target"],"fingerprint":base_row["fingerprint"]}
                    def branch(tag,action,policy,s,control):
                        extra=["--reference",str(refpath),"--branch-step",str(c["step"]),"--force-action",str(action),"--continuation-seed",str(s),"--continuation-policy",policy]+(["--control"] if control else [])
                        return run(tag,"031B-branch-worker.py",extra,lambda path:verify_control(D.verify,A.validate,path,spec,ref,action,s,policy,control),refpath)
                    result["control"]=branch("control",d["chosen"],"attack_first",seed,True)
                    if c["job"]!="control" and result["control"]["status"]=="PASS":
                        m=re.fullmatch(r"a(\d+)-(attack_first|retaliation_aware)-s(\d+)",c["job"])
                        require(m is not None,"archived job name")
                        result["failed_job_replay"]=branch(c["job"],int(m[1]),m[2],int(m[3]),False)
                dump(dest/"lane.json",result)
                return result
            for start in range(0,len(SEEDS),width):
                group=SEEDS[start:start+width]
                with concurrent.futures.ThreadPoolExecutor(max_workers=width) as pool:
                    rows=list(pool.map(lane,group,slots[:len(group)]))
                for row in rows:
                    allrows.append(row)
                    print("REPLAY",json.dumps({"width":width,"seed":row["seed"],"old_baseline_equal":row["old_baseline_equal"],"control":(row["control"] or {}).get("status"),"failed_job_replay":(row["failed_job_replay"] or {}).get("status"),"baseline_diff_sample":row.get("baseline_diff_sample"),"control_diagnostic":(row["control"] or {}).get("diagnostic"),"branch_diagnostic":(row["failed_job_replay"] or {}).get("diagnostic")},ensure_ascii=False),flush=True)
                dump(out/"progress.json",allrows)
            require(F.inventory(data)==original and F.digest(source)==BASE_SHA,"original data changed")
        def passed(r):
            return r["old_baseline_equal"] and (r["control"] or {}).get("status")=="PASS" and (cases[r["seed"]]["job"]=="control" or (r["failed_job_replay"] or {}).get("status")=="PASS")
        known=[r for r in allrows if r["seed"]!=2900214]
        report={"schema":SCHEME,"diagnostic_only":True,"roots_promoted":0,"cases":len(allrows),"order_only_cases_passed":sum(passed(r) for r in known),"order_only_cases_total":len(known),"other_case_passed":sum(passed(r) for r in allrows if r["seed"]==2900214),"original_data_unchanged":True,"rows":allrows}
        dump(out/"report.json",report)
        print("PILOT_RESULT",json.dumps({k:v for k,v in report.items() if k!="rows"}),flush=True)
        print("REPORT",out/"report.json",flush=True)
        return 0 if all(passed(r) for r in known) else 2
if __name__=="__main__":raise SystemExit(main())
