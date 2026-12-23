#!/usr/bin/env python3
"""Castle 0.6: independent A/B teams, frozen for each short batch."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
import fcntl
import gzip
import hashlib
import importlib.util
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys
import time
import traceback
HERE=Path(__file__).resolve().parent
AUDIT=HERE.parent/"026-gym-audit"
sys.path.insert(0,str(AUDIT))
from castle_common import scenario,make_map,validate_records,require,KNOWLEDGE
from lesson_maps029 import BASE_SHA,private_map_dir,digest
from canonical031 import normalize
from castle_replay003 import signature,intervals,replay_action
from castle_collect004 import pick_roots
from castle_policy007 import validate_decision
from castle_team007 import digest as model_digest
from castle_tactics007 import tactics
from castle_round007 import RoundLimit,verify_limit,accepted_seeds
from castle_qwen011 import advise
def module(name,file):
    spec=importlib.util.spec_from_file_location(name,AUDIT/file)
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
A=module("castle_tactical","028A-tactical-pilot.py")
F,L=A.F,A.L
def main():
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--first-seed",type=int,required=True);p.add_argument("--run-id",required=True);p.add_argument("--model-a",type=Path,required=True);p.add_argument("--model-b",type=Path,required=True);a=p.parse_args()
    models={"A":a.model_a.resolve(),"B":a.model_b.resolve()}
    require(all(v.is_file() for v in models.values()),"checkpoint missing")
    model_sha={k:model_digest(v) for k,v in models.items()}
    require(model_sha["A"]!=model_sha["B"],"identical team weights")
    require(a.first_seed>=390001 and (a.first_seed-390001)%8==0,"seed block")
    require(re.fullmatch(r"[0-9]{8}T[0-9]{6}Z-[0-9]+-[0-9]+",a.run_id) is not None and a.run_id.endswith("-"+str(a.first_seed)),"run id")
    root=a.root.resolve();lab=root/"programs/vcmi-gym026";gym=lab/"src";vc=gym/"vcmi";binpath=vc/"rel/bin";data=(binpath/"data").resolve()
    engine=lab/"venv313/bin/python"
    require(data==vc/"data","data path")
    for path,ref in ((gym,"9cdfe841ba9aa6f72a9508ec0c2eafff97efd99b"),(vc,KNOWLEDGE["source_commit"])):
        require(subprocess.check_output(["git","-C",str(path),"rev-parse","HEAD"],text=True).strip()==ref,"source pin")
    require(digest(binpath/"libmlclient.so")=="9cfc966e21b7e8dff29b4258f2fc178bb28dd8b278575cbdaa170fc30dceba93","engine pin")
    require(subprocess.check_output(["git","-C",str(vc),"hash-object",KNOWLEDGE["source_path"]],text=True).strip()==KNOWLEDGE["source_blob"],"creature config pin")
    source=gym/"maps/gym/ml-mini.vmap";require(digest(source)==BASE_SHA,"base map")
    bwrap=shutil.which("bwrap");require(bwrap is not None,"bubblewrap missing")
    base=root/"data/factions/castle/champion040/collection";base.mkdir(parents=True,exist_ok=True)
    with (lab/"026C.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        out=base/("CASTLE-008-"+a.run_id)
        out.mkdir()
        original=F.inventory(data)
        report={"schema":1,"experiment":"CASTLE-0.8","faction":"castle","status":"FAILED","training":False,
                "task_commit":subprocess.check_output(["git","-C",str(HERE),"rev-parse","HEAD"],text=True).strip(),"rows":[],"roots":[],"lanes":[],"workers":8,"training_eligible":False,"model_sha256":model_sha}
        rc=1
        try:
            seeds=tuple(range(a.first_seed,a.first_seed+8))
            policy_plan={seed:(("A","B") if (seed-a.first_seed)%2==0 else ("B","A")) for seed in seeds}
            report["policy_plan"]=policy_plan
            size=sum(x.get("size",0) for x in original.values())
            require(shutil.disk_usage(out).free>100*1024**3+len(seeds)*size,"disk reserve")
            sc=scenario();sc["map_sha256"]=make_map(source,out/"castle.vmap",sc)
            F.dump(out/"scenario.json",sc);F.dump(out/"knowledge.json",KNOWLEDGE)
            jobs=[]
            for seed in seeds:
                lane_dir=out/f"seed-{seed}";lane_dir.mkdir()
                slot=lane_dir/"private-data"
                subprocess.run(["cp","-a","--reflink=auto",str(data),str(slot)],check=True)
                shutil.copy2(out/"castle.vmap",private_map_dir(slot)/"ml-mini.vmap")
                probe=lane_dir/"probe";probe.mkdir()
                marker=".castle-"+lane_dir.name+"-"+out.name
                require(not (data/marker).exists(),"probe collision")
                cmd=F.command(bwrap,data,slot,probe,[str(engine),"-c","from pathlib import Path;import sys;Path(sys.argv[1]).write_text('private')",str(data/marker)])
                st=L.invoke(cmd,F.env_for(probe,binpath,gym),probe/"process.log",30)
                require(st["returncode"]==0 and not any(st[k] for k in ("timeout","leftover_group","forced_cleanup","group_present_after_cleanup")),"namespace probe")
                require(not (data/marker).exists() and (slot/marker).read_text()=="private","namespace isolation")
                for _,other in jobs:require(not (other/marker).exists(),"slot cross-write")
                (slot/marker).unlink()
                jobs.append((lane_dir,slot))
            os.chdir(gym)
            def lane(seed,out,slot,prior=None,extra=()):
                left,right=policy_plan[seed]
                report=prior if prior is not None else {"seed":seed,"policies":[left,right],"status":"FAILED","rows":[],"roots":[],"missing_strata":[]}
                report["status"]="FAILED"
                try:
                    def run(name,seed,reference=None,turn=None,action=None):
                        require(shutil.disk_usage(out).free>=100*1024**3,"disk reserve")
                        case=out/name;case.mkdir()
                        env=F.env_for(case,binpath,gym)
                        env["PYTHONPATH"]=str(AUDIT)+":"+env.get("PYTHONPATH","")
                        for k in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS"):env[k]="1"
                        args=[str(engine),"-u",str(HERE/"castle_dual011.py"),"--out",str(case/"battle"),"--seed",str(seed),"--left",left,"--right",right,"--model-a",str(models["A"]),"--model-b",str(models["B"])]
                        if reference is not None:args.extend(["--reference",str(reference),"--turn",str(turn),"--action",str(action)])
                        st=L.invoke(F.command(bwrap,data,slot,case,args),env,case/"process.log",timeout=360)
                        row=dict(st,seed=seed,left=left,right=right,status="FAILED",case=name,branch_turn=turn,branch_action=action);report["rows"].append(row)
                        F.dump(case/"supervisor.json",row)
                        if st['returncode']==42:
                            row['round_limit']=verify_limit(case,row,model_sha)
                            row['status']='ROUND_LIMIT';F.dump(case/'supervisor.json',row)
                            raise RoundLimit(name)
                        if st["returncode"]!=0 or any(st[k] for k in ("timeout","leftover_group","forced_cleanup","group_present_after_cleanup")):
                            row["worker_log_tail"]=(case/"process.log").read_text(errors="replace")[-12000:]
                            F.dump(case/"supervisor.json",row)
                            print(row["worker_log_tail"],flush=True)
                            raise RuntimeError("dual worker failed: "+str(case))
                        p=case/"battle";rows=[json.loads(l) for l in (p/"decisions.jsonl").read_text().splitlines()]
                        ends={s:json.loads((p/f"terminal-{s}.json").read_text()) for s in (0,1)}
                        result=validate_records(rows,ends)
                        for j,r in enumerate(rows):
                            require(r["policy"]==(left,right)[r["side"]],"team identity")
                            validate_decision(r,rows[:j],seed,model_sha[r["policy"]],action if r["turn"]==turn else None)
                            with gzip.open(p/f"graph-{r['turn']:04d}.json.gz","rb") as f:raw=f.read()
                            require(hashlib.sha256(raw).hexdigest()==r["graph_sha256"],"graph digest")
                            require(json.loads(raw)["active_action_ids"]==r["legal_ids"],"graph legality")
                            require(hashlib.sha256(normalize(raw)).hexdigest()==r["canonical_sha256"],"canonical graph hash")
                            require(tactics(json.loads(normalize(raw)),r).tolist()==r['tactical'],'tactical feature recomputation')
                            require(r["policy"]==(left,right)[r["side"]],"policy identity")
                        terminal_hashes={}
                        for side,end in ends.items():
                            with gzip.open(p/f"terminal-{side}-graph.json.gz","rb") as f:raw=f.read()
                            require(hashlib.sha256(raw).hexdigest()==end["graph_sha256"],"terminal graph digest")
                            require(json.loads(raw)["active_action_ids"]==[],"terminal legal actions")
                            terminal_hashes[side]=hashlib.sha256(normalize(raw)).hexdigest()
                            require(end["values"][1-end["winner"]]==0,"loser retains army value")
                        saved=json.loads((p/"result.json").read_text())
                        require(saved["model_sha256"]==model_sha and {k:model_digest(v) for k,v in models.items()}==model_sha,"model provenance")
                        require(saved["terminal_protocol"]=="initial_connect_observation_then_first_terminal_ack","terminal protocol")
                        require(saved["lifetime_protocol"]=="retain_both_envs_and_park_workers_until_process_exit","lifetime protocol")
                        require(all(saved[k]==v for k,v in result.items()),"worker result mismatch")
                        require(digest(slot/"Maps/gym/ml-mini.vmap")==sc["map_sha256"],"private map changed")
                        row.update(result,status="PASS",initial_graph_sha256=rows[0]["graph_sha256"])
                        F.dump(case/"supervisor.json",row);F.dump(out/"progress.json",report)
                        print("CASTLE_BATTLE",seed,name,len(report["rows"]),"/10 max",result["winner"],result["loss_pct"],flush=True)
                        return rows,result,terminal_hashes
                    if prior is None:
                        for seed in (seed,):
                            baseline,result,terminal=run(f"{seed}-baseline",seed)
                            repeat,control,control_terminal=run(f"{seed}-control",seed)
                            require(len(baseline)==len(repeat) and all(signature(x)==signature(y) and x["chosen"]==y["chosen"] for x,y in zip(baseline,repeat)),"full dual control mismatch")
                            require(result==control and terminal==control_terminal,"terminal control mismatch")
                            pool,missing=pick_roots(baseline,seed)
                            # Short cycles: choose one predeclared stratum per side, not by outcome.
                            modes=("opening","shoot","later","movement")
                            preferred=modes[((seed-390001)//2)%len(modes)]
                            roots=[]
                            for side in (0,1):
                                eligible=[r for r in pool if r["side"]==side]
                                require(eligible,"no eligible root for side")
                                spec=next((r for r in eligible if r["mode"]==preferred),eligible[0])
                                roots.append(dict(spec,actions=spec["actions"][:4]))
                            report["preferred_stratum"]=preferred
                            report["missing_strata"]=missing
                            require({r["side"] for r in roots}=={0,1},"both sides need eligible root")
                            ref=out/f"{seed}-baseline/battle/decisions.jsonl"
                            for spec in roots:
                                turn=spec["turn"]
                                record=dict(spec,seed=seed,policies=[left,right],root_sha256=baseline[turn-1]["canonical_sha256"],complete=False,outcomes=[])
                                report["roots"].append(record)
                                for action in spec["actions"]:
                                    if action==spec["baseline_action"]:
                                        rows,final=baseline,result
                                        case=f"{seed}-baseline"
                                    else:
                                        case=f"{seed}-t{turn}-a{action}"
                                        rows,final,_=run(case,seed,ref,turn,action)
                                        require(len(rows)>=turn,"root coverage")
                                        for row in rows[:turn]:
                                            require(row["chosen"]==replay_action(row,baseline,turn,action),"branch prefix action")
                                    record["outcomes"].append(dict(intervals(rows,final["final_values"],turn),action=action,case=case,
                                        action_type=baseline[turn-1]["action_types"][str(action)],winner=final["winner"]))
                                require(len(record["outcomes"])==len(spec["actions"]),"alternative coverage")
                                record["complete"]=True
                                F.dump(out/"progress.json",report)
                    else:
                        ref=out/f"{seed}-baseline/battle/decisions.jsonl"
                        baseline=[json.loads(l) for l in ref.read_text().splitlines()]
                        for plan in extra:
                            turn=plan["turn"];action=plan["action"]
                            matches=[r for r in report["roots"] if r["turn"]==turn]
                            require(len(matches)==1,"Qwen root missing");record=matches[0]
                            root=baseline[turn-1]
                            require(record["complete"] and root["policy"]==plan["team"] and root["canonical_sha256"]==plan["root_sha256"]==record["root_sha256"] and action in root["legal_ids"] and action not in record["actions"],"Qwen plan legality/provenance")
                            name=f"{seed}-t{turn}-a{action}"
                            rows,final,_=run(name,seed,ref,turn,action)
                            require(len(rows)>=turn,"Qwen root coverage")
                            for row in rows[:turn]:
                                require(row["chosen"]==replay_action(row,baseline,turn,action),"Qwen prefix")
                            record["actions"].append(action)
                            record["outcomes"].append(dict(intervals(rows,final["final_values"],turn),action=action,case=name,action_type=root["action_types"][str(action)],winner=final["winner"]))
                            record.setdefault("qwen_actions",[]).append(action)
                            F.dump(out/"progress.json",report)
                    require(report["roots"] and all(r["complete"] for r in report["roots"]),"root coverage")
                    report["status"]="PASS"
                except RoundLimit as e:
                    report.update(status='ROUND_LIMIT',excluded_case=str(e))
                except Exception as e:
                    traceback.print_exc()
                    report.update(error=str(e),error_type=type(e).__name__)
                finally:
                    F.dump(out/"report.json",report)
                    print("CASTLE_LANE",seed,report["status"],len(report["rows"]),len(report["roots"]),flush=True)
                return report
            def aggregate(results):
                report["lanes"]=[{k:v for k,v in r.items() if k not in ("rows","roots")} for r in results]
                report["rows"]=[row for r in results for row in r["rows"]]
                report["roots"]=[row for r in results for row in r["roots"]]
                F.dump(out/"progress.json",report)
            with ThreadPoolExecutor(max_workers=8) as pool:
                futures=[pool.submit(lane,seed,job[0],job[1]) for seed,job in zip(seeds,jobs)]
                results=[future.result() for future in futures]
            aggregate(results)
            accepted_seeds(report["lanes"],seeds)
            report["qwen"]={"status":"OFF","plans":[],"reason":"CHAMPION040 controlled experiment"}
            F.dump(out/"qwen.json",report["qwen"])
            plans=report["qwen"]["plans"]
            for i,(seed,job) in enumerate(zip(seeds,jobs)):
                extra=[p for p in plans if p["seed"]==seed]
                if extra:
                    require(results[i]["status"]=="PASS","Qwen lane status")
                    results[i]=lane(seed,job[0],job[1],prior=results[i],extra=extra)
                    aggregate(results)
                    if results[i]["status"]=="FAILED":raise RuntimeError("Qwen replay failure")
            aggregate(results)
            complete=[r for r in report["roots"] if r["complete"]]
            report["coverage"]={"complete_roots":len(complete),"unique_root_graphs":len({r["root_sha256"] for r in complete}),
                  "actions_by_type":dict(Counter(str(o["action_type"]) for r in complete for o in r["outcomes"])),
                  "root_modes":dict(Counter(r["mode"] for r in complete)),
                  "terminal_battles":sum(r["status"]=="PASS" for r in report["rows"])}
            good=accepted_seeds(report["lanes"],seeds)
            report["accepted_seeds"]=sorted(good)
            report["excluded_seeds"]=sorted(set(seeds)-good)
            report["status"]="CASTLE_POLICY_COLLECTION_COMPLETE";rc=0
        except Exception as e:
            traceback.print_exc();report.update(error=str(e),error_type=type(e).__name__)
        finally:
            report["original_data_unchanged"]=F.inventory(data)==original
            if not report["original_data_unchanged"]:report["status"]="FAILED";rc=1
            F.dump(out/"report.json",report)
            print("REPORT",out/"report.json",flush=True)
        return rc
if __name__=="__main__":raise SystemExit(main())
