#!/usr/bin/env python3
"""G002C1: reuse proven V15 export and verify exact G002 choices offline."""
import argparse
import gzip
import json
import os
from pathlib import Path
import subprocess
import time
import numpy as np
import torch
import onnx
from onnx import helper as H, TensorProto as T
import export_g001c as E
from audit_g001 import audit
from model_g001 import load,tensorize,best
from tie_g002 import EPS,select
from statistics import mean

SHA="65d9b6cb3729e83bee83fc410fe428522267ccbcea5ccdc78c4bb681078947f4"
REPORT_SHA="a94135d3687c9b10872ac3f2a630262a3542ebd64daf52f16adf4ff353b41317"
SNAPSHOT="bfc459081cc8516dee5a0c19f52bbd8c3ac7077b"
PREFIXES=tuple("research/control/reports/"+s for s in ("NIGHT029","NIGHT030","NIGHT031D"))

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--root",type=Path,required=True)
    a=p.parse_args()
    root=a.root.resolve()
    base=root/"data/learning031"
    ck=E.find_exact(base,"G002-*/G002.pt",SHA)
    rp=E.find_exact(base,"G002-*/report.json",REPORT_SHA)
    E.require(ck.parent==rp.parent,"checkpoint/report session mismatch")
    saved=json.loads(rp.read_text())
    E.require(saved["status"]=="OFFLINE_TRAINING_COMPLETE" and saved["snapshot"]==SNAPSHOT and saved["learning"]["checkpoint_sha256"]==SHA,"training evidence")
    out=base/("G002C1-"+time.strftime("%Y%m%dT%H%M%SZ",time.gmtime())+"-"+str(os.getpid()))
    out.mkdir(exist_ok=False)
    report={"schema":1,"experiment":"G002C1","status":"FAILED","checkpoint_sha256":SHA,"source_report_sha256":REPORT_SHA,"snapshot":SNAPSHOT,"task_commit":subprocess.check_output(["git","-C",str(Path(__file__).parent),"rev-parse","HEAD"],text=True).strip(),"training_performed":False,"side":"attacker","new_battles":0,"checked_roots":0,"checked_battle_decisions":0,"checked_graph_variants":0,"max_abs_score_error":0.0,"torch":str(torch.__version__),"onnx":onnx.__version__,"onnxruntime":E.ort.__version__,"numpy":np.__version__}
    rc=1
    try:
        torch.set_num_threads(1)
        torch.set_num_interop_threads(1)
        torch.use_deterministic_algorithms(True)
        model=load(ck)
        strict=E.session(E.export(model))
        proto=E.export(model,tie_epsilon=EPS)
        report.update(tie_epsilon=EPS,strict_mismatches=[],selection_changes=[],root_results=[])
        meta={x.key:x.value for x in proto.metadata_props}
        meta.pop("g001_checkpoint_sha256",None)
        meta.update(g002_checkpoint_sha256=SHA,policy="G002C1 epsilon lexicographic",tie_epsilon=str(EPS))
        H.set_model_props(proto,meta)
        proto.producer_name="VCMI-NeuralAI/G002"
        onnx.checker.check_model(proto,full_check=True)
        candidate=out/"candidate.onnx"
        onnx.save(proto,candidate)
        native=E.session(proto)
        E.require([i.name for i in native.get_inputs()]==["x_"+k for k in model.kinds]+["edge_index_flat","edge_attr_flat","edge_lengths","active_action_ids"],"native input ABI")
        E.require([o.name for o in native.get_outputs()]==list(E.NAMES),"native output ABI")
        debug=onnx.ModelProto()
        debug.CopyFrom(proto)
        debug.graph.output.append(H.make_tensor_value_info("g001_scores",T.FLOAT,["A",6]))
        oracle=E.session(debug)
        def compare(normal,variant,where,expected=None):
            x=tensorize(normal,model.ns,model.es)
            with torch.no_grad():truth=model(x)
            old_want=int(x[2][best(truth,x[2])])
            want=select(truth,x[2])
            if expected is not None:E.require(old_want==expected,"training report choice mismatch "+where)
            feed=E.pack(variant,model)
            E.require(np.array_equal(feed["active_action_ids"],x[2].numpy()),"legal action order "+where)
            action,prob,value,ids=native.run(None,feed)
            scores=oracle.run(["g001_scores"],feed)[0]
            strict_action=int(strict.run(["action"],feed)[0])
            E.require(scores.shape==tuple(truth.shape) and np.isfinite(scores).all(),"score shape "+where)
            report["max_abs_score_error"]=max(report["max_abs_score_error"],float(np.max(np.abs(scores-truth.numpy()))))
            E.require(np.allclose(scores,truth.numpy(),atol=2e-5,rtol=2e-4),"score mismatch "+where)
            def detail(action_id):
                i=feed["active_action_ids"].tolist().index(action_id)
                return {"action":action_id,"torch_enemy":float((truth[i,0]+truth[i,3])/2),"torch_own":float((truth[i,1]+truth[i,4])/2),"onnx_enemy":float((scores[i,0]+scores[i,3])/2),"onnx_own":float((scores[i,1]+scores[i,4])/2)}
            if strict_action!=old_want:
                report["strict_mismatches"].append({"where":where,"torch_strict":detail(old_want),"onnx_strict":detail(strict_action)})
            if want!=old_want:
                report["selection_changes"].append({"where":where,"before":detail(old_want),"after":detail(want)})
            E.require(action.shape==() and action.dtype==np.int64 and int(action)==want,"action mismatch "+where+" expected "+str(want)+" got "+str(action))
            E.require(np.array_equal(ids,feed["active_action_ids"]) and prob.dtype==np.float32 and np.array_equal(prob,(ids==want).astype(np.float32)) and value.shape==(1,) and np.isfinite(value).all(),"native output contract "+where)
            report["checked_graph_variants"]+=1
            return want
        states,ns,es,counts,duplicates=audit(root,SNAPSHOT,PREFIXES,49,(181,5251,21004),100,5)
        E.require(len(states)==181 and not duplicates and ns==model.ns and es==model.es,"dataset identity")
        expected={x["id"]:x["choices"]["G002"]["action"] for group in ("development","validation") for x in saved["learning"]["final"][group]["per_position"]}
        E.require(len(expected)==181 and set(expected)=={r["label"]["id"] for r in states},"training report coverage")
        for r in states:
            key=r["label"]["id"]
            chosen=compare(r["graph"],r["graph"],key,expected[key])
            l=r["label"]
            values={}
            for row in l["labels"]:
                pol=row["by_policy"]
                values[row["action"]]=tuple(float((torch.tensor(pol["attack_first"][k]/100,dtype=torch.float32)+torch.tensor(pol["retaliation_aware"][k]/100,dtype=torch.float32))/2)*100 for k in ("enemy_mean_pct","own_mean_pct"))
            e,o=values[chosen];old_e,old_o=values[expected[key]]
            report["root_results"].append({"id":key,"split":l["split"],"family":r["family"],"strict_action":expected[key],"action":chosen,"enemy_loss_pct":e,"own_loss_pct":o,"strict_enemy_loss_pct":old_e,"strict_own_loss_pct":old_o})
            report["checked_roots"]+=1
            if report["checked_roots"]%20==0:print("ROOT_PARITY",report["checked_roots"],"/181",flush=True)
        old=E.find_exact(base,"G001B-*/report.json",E.BATTLE_REPORT_SHA)
        evidence=json.loads(old.read_text())
        battles=[r for r in evidence["rows"] if r["policy"]=="G001"]
        E.require(len(battles)==10 and sum(r["steps"] for r in battles)==196,"reference count")
        for r in battles:
            path=old.parent/f"seed-{r['seed']}"/r["tag"]/"battle"
            E.require(r["status"]=="PASS" and r["completion"]=="terminal" and E.verify_stream(path)==r["canonical_evidence"],"frame evidence")
            trace=[json.loads(line) for line in (path/"trace.jsonl").read_text().splitlines()]
            E.require(len(trace)==3+2*r["steps"] and trace[0]["model_sha256"]==E.MODEL_SHA and trace[1]["sha256"]==r["initial"] and trace[-1]["final_sha256"]==r["final"],"trace evidence")
            with gzip.open(path/"observations.jsonl.gz","rb") as f,gzip.open(path/"observations-raw.jsonl.gz","rb") as raw:
                for dec in trace[2:-1:2]:
                    normal=json.loads(f.readline());uncanon=json.loads(raw.readline())
                    E.require(normal["active_action_ids"]==dec["legal_ids"]==uncanon["active_action_ids"],"legal list")
                    where=str((r["seed"],r["tag"],dec["step"]))
                    compare(normal,normal,where+" canonical")
                    compare(normal,uncanon,where+" raw")
                    report["checked_battle_decisions"]+=1
                E.require(bool(f.readline()) and not f.read(1) and bool(raw.readline()) and not raw.read(1),"frame coverage")
            print("BATTLE_PARITY",r["seed"],r["tag"],report["checked_battle_decisions"],"/196",flush=True)
        E.require((report["checked_roots"],report["checked_battle_decisions"],report["checked_graph_variants"])==(181,196,573),"coverage")
        E.require(E.digest(ck)==SHA and E.digest(rp)==REPORT_SHA and E.digest(old)==E.BATTLE_REPORT_SHA,"source changed")
        report["root_summary"]={}
        for split in ("development","validation"):
            rows=[r for r in report["root_results"] if r["split"]==split]
            report["root_summary"][split]={"positions":len(rows),"changed":sum(r["action"]!=r["strict_action"] for r in rows),**{k:mean(r[k] for r in rows) for k in ("enemy_loss_pct","own_loss_pct","strict_enemy_loss_pct","strict_own_loss_pct")}}
        final=out/"G002-attacker.onnx"
        candidate.replace(final)
        report.update(status="ONNX_PARITY_COMPLETE",onnx_sha256=E.digest(final),onnx_file=final.name,model_bytes=final.stat().st_size)
        rc=0
    except Exception as exc:
        import traceback
        traceback.print_exc()
        report.update(error_type=type(exc).__name__,error=str(exc))
    (out/"report.json").write_text(json.dumps(report,indent=2,sort_keys=True,allow_nan=False)+"\n")
    print("G002C1_RESULT",json.dumps(report,ensure_ascii=False),flush=True)
    print("REPORT",out/"report.json",flush=True)
    return rc

if __name__=="__main__":raise SystemExit(main())
