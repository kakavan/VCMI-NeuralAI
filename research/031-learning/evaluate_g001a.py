#!/usr/bin/env python3
"""Frozen G001 evaluation on six later NIGHT031D batches. No training or engine."""
import argparse
import json
from pathlib import Path
import statistics
import time
import subprocess
from collections import Counter
import torch
from audit029 import require,digest,dump,POLICIES
from audit_g001 import audit,SNAPSHOT
from model_g001 import load,tensorize,best
from tactical_policy028 import choose

FRESH="557a11e97474aa6cc0a3aaba940a77a8a9e502da"
MODEL_SHA="049d52617e0bf1c60c8f5c2af372eb717fb209402b850b58e4846f35c529a024"
INDEX_SHA="414a32ba75f57ec8f8380faf266574dd2adb9ee2289d222aea9d708ba616c763"
REPORT_SHA="105b4164a1143925aaf0cacc1e7e34ae920ecbe90d2a6aca593713b31576bf14"
def main():
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);a=p.parse_args()
    root=a.root.resolve()
    matches=[p.parent for p in (root/"data/learning031").glob("G001-*/G001.pt") if digest(p)==MODEL_SHA]
    require(len(matches)==1,"expected one matching G001 checkpoint")
    source=matches[0]
    # Verify original report fields, rather than relying on formatting of copied JSON.
    original=json.loads((source/"report.json").read_text())
    require(original["training_completed"] is True and original["snapshot"]==SNAPSHOT and original["task_commit"]=="c6b05872d76eccd9a968c45f89f9cfdbe93b3114","training provenance")
    require(original["learning"]["checkpoint_sha256"]==MODEL_SHA and original["dataset_index_sha256"]==INDEX_SHA,"checkpoint provenance")
    require(digest(source/"dataset-index.json")==INDEX_SHA,"training index hash")
    index=json.loads((source/"dataset-index.json").read_text())
    require(len(index)==104,"training index count")
    old_initial={x["initial"] for x in index};old_root={x["root"] for x in index}
    old_ids={x["id"] for x in index}
    out=root/"data/learning031"/("G001A-"+time.strftime("%Y%m%dT%H%M%SZ",time.gmtime())+"-"+str(__import__("os").getpid()))
    out.mkdir(parents=True,exist_ok=False)
    report={"schema":1,"experiment":"G001A","model_sha256":MODEL_SHA,"source_report_sha256":digest(source/"report.json"),"uploaded_report_sha256":REPORT_SHA,"training_snapshot":SNAPSHOT,"evaluation_snapshot":FRESH,"task_commit":subprocess.check_output(["git","-C",str(Path(__file__).resolve().parent),"rev-parse","HEAD"],text=True).strip(),"training_performed":False,"new_battles":0,"promoted":False}
    rc=1
    try:
        states,ns,es,counts,dups=audit(root,FRESH,("research/control/reports/NIGHT031D/20261222T094834Z-1744487",),6,(18,693,2772),10,0)
        overlap=[r["label"]["id"] for r in states if r["initial"] in old_initial or r["root"] in old_root or r["label"]["id"] in old_ids]
        states=[r for r in states if r["label"]["id"] not in overlap]
        require(len(states)>=10,"insufficient fresh states")
        torch.set_num_threads(2);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
        model=load(source/"G001.pt")
        require(model.ns==ns and all(k in model.es and model.es[k]==v for k,v in es.items()),"unseen graph schema")
        rows=[]
        with torch.no_grad():
            for r in states:
                g,l=r["graph"],r["label"]
                x=tensorize(g,model.ns,model.es)
                t=time.perf_counter();pred=model(x);ms=(time.perf_counter()-t)*1000
                ids=g["active_action_ids"]
                require(torch.equal(pred,model(x)),"inference repeatability")
                y=torch.tensor([[v for p in POLICIES for v in (a["by_policy"][p]["enemy_mean_pct"]/100,a["by_policy"][p]["own_mean_pct"]/100,a["by_policy"][p]["wins"]/len(a["by_policy"][p]["outcomes"]))] for a in l["labels"]],dtype=torch.float32)
                kind={a["action"]:a["type"] for a in l["labels"]}
                af=l["baseline_action"];ra=choose(g,ids,kind,"retaliation_aware",l["seed"],l["step"])
                choices={"G001":best(pred,x[2]),"attack_first":ids.index(af),"retaliation_aware":ids.index(ra),"oracle":best(y,x[2])}
                truth=(y[:,0]+y[:,3])/2;own=(y[:,1]+y[:,4])/2
                row={"id":l["id"],"family":r["family"],"target":l["target"],"step":l["step"],"legal_actions":len(ids),"inference_ms":ms,"mse":float(((pred-y)**2).mean()),"choices":{k:{"action":ids[i],"type":kind[ids[i]],"enemy_loss_pct":float(truth[i])*100,"own_loss_pct":float(own[i])*100,"enemy_regret_pp":float(truth.max()-truth[i])*100} for k,i in choices.items()}}
                rows.append(row);print("FRESH_POSITION",json.dumps(row),flush=True)
        mean=statistics.mean
        results={k:{m:mean(r["choices"][k][m] for r in rows) for m in ("enemy_loss_pct","own_loss_pct","enemy_regret_pp")} for k in rows[0]["choices"]}
        comparisons={}
        for k in ("attack_first","retaliation_aware"):
            v=[r["choices"]["G001"]["enemy_loss_pct"]-r["choices"][k]["enemy_loss_pct"] for r in rows]
            comparisons[k]={"mean_enemy_gain_pp":mean(v),"better":sum(x>1e-6 for x in v),"equal":sum(abs(x)<=1e-6 for x in v),"worse":sum(x< -1e-6 for x in v)}
        require(digest(source/"G001.pt")==MODEL_SHA,"model changed")
        report.update(status="FRESH_EVALUATION_COMPLETE",audit=counts,duplicate_exclusions=dups,training_overlap_exclusions=overlap,positions=len(rows),actions=sum(r["legal_actions"] for r in rows),families=dict(Counter(r["family"] for r in rows)),mse=mean(r["mse"] for r in rows),inference_ms_median=statistics.median(r["inference_ms"] for r in rows),inference_ms_max=max(r["inference_ms"] for r in rows),policies=results,comparisons=comparisons,per_position=rows)
        rc=0
    except Exception as e:
        import traceback
        traceback.print_exc()
        report.update(status="FAILED",error_type=type(e).__name__,error=str(e))
    dump(out/"report.json",report)
    print("G001A_RESULT",json.dumps({k:v for k,v in report.items() if k!="per_position"}),flush=True)
    print("REPORT",out/"report.json",flush=True)
    return rc
if __name__=="__main__":raise SystemExit(main())
