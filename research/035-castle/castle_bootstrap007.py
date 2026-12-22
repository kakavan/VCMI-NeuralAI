"""Read approved Castle evidence, recompute labels from measured trajectories."""
import gzip
import hashlib
import json
from functools import lru_cache
from pathlib import Path
import numpy as np
from canonical031 import normalize
from castle_common import validate_records,scenario
from castle_replay003 import intervals,replay_action
from castle_team007 import matrix,labels,digest,require
import castle_policy007 # adds exact direct-feature module path

BOOT={
    "4a0062249c75530737a80c391e32c58ba239e2d8f6c06d90e32a3ff8ab44df9b":("CASTLE_REPLAY_PILOT_COMPLETE",16),
    "989218f76e0c8eead6710796b987bdc69fd99c22922bc7c523b92cdd8a052080":("CASTLE_STRATIFIED_COLLECTION_COMPLETE",127),
    "38a3ca5e0291cf941bef796ac13498ec76387e8edc288a67131bbbc8db7d1bb9":("CASTLE_POLICY_COLLECTION_COMPLETE",253),
}

def read_batch(batch,report,neural=False):
    require(report["original_data_unchanged"] is True and report["faction"]=="castle" and report["training"] is False,"source report")
    sc=json.loads((batch/"scenario.json").read_text())
    require(all(sc[k]==v for k,v in scenario().items()),"fixed Castle army")
    require(digest(batch/"castle.vmap")==sc["map_sha256"],"map hash")
    cases={(r["seed"],r["case"]):r for r in report["rows"]}
    require(len(cases)==len(report["rows"]),"case uniqueness")
    @lru_cache(maxsize=6)
    def read(seed,name):
        r=cases[seed,name]
        require(r["status"]=="PASS" and r["returncode"]==0 and not any(r[k] for k in ("timeout","leftover_group","forced_cleanup","group_present_after_cleanup")),"case gate")
        lane=batch/f"seed-{seed}"; p=(lane if lane.is_dir() else batch)/name/"battle"
        rows=[json.loads(line) for line in (p/"decisions.jsonl").read_text().splitlines()]
        ends={s:json.loads((p/f"terminal-{s}.json").read_text()) for s in (0,1)}
        result=validate_records(rows,ends)
        require(all(r[k]==v for k,v in result.items()),"case report mismatch")
        saved=json.loads((p/"result.json").read_text())
        require(all(saved[k]==v for k,v in result.items()),"case result mismatch")
        return p,rows,result["final_values"]
    def features(p,row):
        with gzip.open(p/f"graph-{row['turn']:04d}.json.gz","rb") as f:raw=f.read()
        norm=normalize(raw)
        require(hashlib.sha256(raw).hexdigest()==row["graph_sha256"] and hashlib.sha256(norm).hexdigest()==row["canonical_sha256"],"training graph identity")
        return matrix(json.loads(norm),row)
    xs=[];ys=[];groups=[];seen=set();analysis={};worst=[]
    def add(row,x,a,z):
        j=row["legal_ids"].index(a)
        xs.append(x[j].copy());ys.append(labels(z));groups.append(row["canonical_sha256"])
    if neural:
        for seed in sorted({s for s,_ in cases}):
            p,rows,final=read(seed,f"{seed}-baseline")
            for row in rows:
                a=row["chosen"];z=intervals(rows,final,row["turn"]);x=features(p,row)
                add(row,x,a,z);seen.add((seed,row["turn"],a))
                k=str(row["action_types"][str(a)]);o,e=z["interval_loss_pct"]["1"]
                pred=np.asarray(row["forecast"][row["legal_ids"].index(a)],dtype=np.float32)
                require(row["model_sha256"]==report["model_sha256"] and pred.shape==(10,) and np.isfinite(pred).all(),"recorded forecast")
                acc=analysis.setdefault(k,{"count":0,"own_loss_1_sum_pp":0.,"enemy_loss_1_sum_pp":0.,"own_loss_5_sum_pp":0.,"enemy_loss_5_sum_pp":0.,"abs_error_sum":[0.]*10,"exploration":0,"guard":0})
                acc["count"]+=1;acc["own_loss_1_sum_pp"]+=o;acc["enemy_loss_1_sum_pp"]+=e
                acc["own_loss_5_sum_pp"]+=z["interval_loss_pct"]["5"][0];acc["enemy_loss_5_sum_pp"]+=z["interval_loss_pct"]["5"][1]
                acc["abs_error_sum"]=(np.asarray(acc["abs_error_sum"])+abs(pred-labels(z))).tolist()
                acc["exploration"]+=int(row["explore"]);acc["guard"]+=int(row["inactivity_guard"])
                worst.append({"seed":seed,"turn":row["turn"],"side":row["side"],"action":a,"type":k,"own_loss_1_pp":o,"enemy_loss_1_pp":e,"root_sha256":row["canonical_sha256"]})
    for r in report["roots"]:
        require(r["complete"] is True,"incomplete root")
        seed=r["seed"];turn=r["turn"];p,base,final=read(seed,f"{seed}-baseline")
        row=base[turn-1];require(row["side"]==r["side"] and row["canonical_sha256"]==r["root_sha256"] and row["chosen"]==r["baseline_action"],"root identity")
        require(set(r["actions"])=={o["action"] for o in r["outcomes"]} and len(r["actions"])==len(r["outcomes"])==len(set(r["actions"])),"root action coverage")
        x=features(p,row)
        for o in r["outcomes"]:
            a=o["action"];name=f"{seed}-baseline" if a==r["baseline_action"] else f"{seed}-t{turn}-a{a}"
            require(o["case"]==name and o["action_type"]==row["action_types"][str(a)],"action join")
            _,branch,terminal=read(seed,name)
            require(len(branch)>=turn and branch[turn-1]["chosen"]==a,"branch reached")
            for q in branch[:turn]:require(q["chosen"]==replay_action(q,base,turn,a),"branch replay")
            z=intervals(branch,terminal,turn)
            require(all(o[k]==v for k,v in z.items()) and o["winner"]==cases[seed,name]["winner"],"interval label mismatch")
            if (seed,turn,a) not in seen:
                add(row,x,a,z);seen.add((seed,turn,a))
    require(xs,"empty experience")
    return np.stack(xs),np.stack(ys),np.asarray(groups),{"by_action_type":analysis,"largest_immediate_own_losses":sorted(worst,key=lambda x:-x["own_loss_1_pp"])[:20]}

def bootstrap(root):
    base=root/"data/factions/castle/counterfactuals"
    found={}
    for path in base.glob("CASTLE-003*/report.json"):
        h=digest(path)
        if h in BOOT:
            require(h not in found,"duplicate approved report");found[h]=path
    require(set(found)==set(BOOT),"three approved Castle reports required")
    parts=[]
    for h,(status,count) in BOOT.items():
        path=found[h];r=json.loads(path.read_text())
        require(r["status"]==status,"bootstrap status")
        x,y,g,_=read_batch(path.parent,r)
        require(len(x)==count,"bootstrap action count");parts.append((x,y,g))
        print("CASTLE_BOOTSTRAP_AUDIT",path.parent.name,len(x),flush=True)
    return tuple(np.concatenate([p[i] for p in parts]) for i in range(3))
