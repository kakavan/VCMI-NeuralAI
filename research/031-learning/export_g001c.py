#!/usr/bin/env python3
"""G001C: export the exact GNN to the V15 native MMAI ONNX ABI.
Only the attacker (side 0) is supported by this first export.
No modification of checkpoints or game files.
"""
import argparse
import ast
import gzip
import json
from pathlib import Path
import subprocess
import sys
import time
import numpy as np
import onnx
from onnx import helper as H, numpy_helper as NH, TensorProto as T
import onnxruntime as ort
import torch
from bridge_g001b import MODEL_SHA, digest, require
from model_g001 import load,tensorize,best

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"026-gym-audit"))
from canonical031 import verify_stream

BATTLE_REPORT_SHA="e689c42c15f9a969761b473331f992b9544c05729116b37452d45e6144167344"
NAMES=("action","active_probs","value","active_action_ids_out")

def export(model, tie_epsilon=None):
    # Explicit opset-18 graph rather than tracing a fixed number of edges.
    # ScatterND(add) preserves multiple incoming messages.
    nodes=[];weights=[];inputs=[];counter=0
    def fresh(prefix):
        nonlocal counter
        counter+=1
        return f"{prefix}_{counter}"
    def const(value,dtype=None):
        name=fresh("c")
        weights.append(NH.from_array(np.asarray(value,dtype=dtype),name))
        return name
    def op(kind,*args,out=None,**attrs):
        name=out or fresh(kind)
        nodes.append(H.make_node(kind,list(args),[name],**attrs))
        return name
    def zero(shape):
        return op("ConstantOfShape",shape,value=NH.from_array(np.array([0],np.float32)))
    def ones(shape):
        return op("ConstantOfShape",shape,value=NH.from_array(np.array([1],np.float32)))
    def linear(x,m):
        w=const(m.weight.detach().cpu().numpy().T.copy(),np.float32)
        bias=const(m.bias.detach().cpu().numpy(),np.float32)
        return op("Add",op("MatMul",x,w),bias)
    ax0=const([0],np.int64);ax1=const([1],np.int64)
    def slice_axis(x,start,end,axis):
        return op("Slice",x,start,end,ax0 if axis==0 else ax1)
    kinds=model.kinds;rels=model.rels;hidden=model.hidden
    maxattr=max(model.es.values())
    require(bool(rels) and maxattr>0,"empty edge schema")
    for k in kinds:
        inputs.append(H.make_tensor_value_info("x_"+k,T.FLOAT,["N_"+k,model.ns[k]]))
    inputs.extend([
        H.make_tensor_value_info("edge_index_flat",T.INT64,[2,"E"]),
        H.make_tensor_value_info("edge_attr_flat",T.FLOAT,["E",maxattr]),
        H.make_tensor_value_info("edge_lengths",T.INT32,[len(rels)]),
        H.make_tensor_value_info("active_action_ids",T.INT64,["A"]),
    ])
    ids="active_action_ids"
    ends=op("CumSum",op("Cast","edge_lengths",to=T.INT64),const(0,np.int64))
    start=const([0],np.int64)
    rel_data=[]
    for j,key in enumerate(rels):
        src,_,dst=ast.literal_eval(key)
        end=op("Gather",ends,const([j],np.int64),axis=0)
        idx=slice_axis("edge_index_flat",start,end,1)
        attrs=slice_axis("edge_attr_flat",start,end,0)
        # Keep a dynamic E x 0 tensor for relations with zero attributes.
        attrs=slice_axis(attrs,const([0],np.int64),const([model.es[key]],np.int64),1)
        si=op("Gather",idx,const(0,np.int64),axis=0)
        di=op("Unsqueeze",op("Gather",idx,const(1,np.int64),axis=0),ax1)
        rel_data.append((src,dst,si,di,attrs))
        start=end
    h={k:op("Relu",linear("x_"+k,model.enc[k])) for k in kinds}
    for layer in range(2):
        sums={k:zero(op("Shape",h[k])) for k in kinds}
        count_shapes={k:op("Concat",op("Gather",op("Shape",h[k]),const([0],np.int64),axis=0),const([1],np.int64),axis=0) for k in kinds}
        counts={k:zero(count_shapes[k]) for k in kinds}
        for j,(src,dst,si,di,attrs) in enumerate(rel_data):
            msg=linear(op("Concat",op("Gather",h[src],si,axis=0),attrs,axis=1),model.msg[layer][j])
            sums[dst]=op("Add",sums[dst],op("ScatterND",zero(op("Shape",h[dst])),di,msg,reduction="add"))
            counts[dst]=op("Add",counts[dst],op("ScatterND",zero(count_shapes[dst]),di,ones(op("Shape",di)),reduction="add"))
        h={k:op("Relu",op("Add",linear(h[k],model.self_layers[layer][k]),op("Div",sums[k],op("Max",counts[k],const(1,np.float32))))) for k in kinds}
    ctx=op("Concat",*[op("ReduceMean",h[k],ax0,keepdims=1) for k in kinds],axis=1)
    ctx=op("Expand",ctx,op("Concat",op("Shape",ids),const([hidden*len(kinds)],np.int64),axis=0))
    score=linear(op("Relu",linear(op("Concat",op("Gather",h["Action"],ids,axis=0),ctx,axis=1),model.out[0])),model.out[2])
    op("Identity",score,out="g001_scores")
    def col(i):return op("Gather","g001_scores",const(i,np.int64),axis=1)
    half=const(0.5,np.float32)
    enemy=op("Mul",op("Add",col(0),col(3)),half)
    own=op("Mul",op("Add",col(1),col(4)),half)
    top=op("ReduceMax",enemy,keepdims=0)
    mask=op("Equal",enemy,top) if tie_epsilon is None else op("LessOrEqual",op("Sub",top,enemy),const(tie_epsilon,np.float32))
    own_best=op("ReduceMin",op("Where",mask,own,const(np.inf,np.float32)),keepdims=0)
    own_mask=op("Equal",own,own_best) if tie_epsilon is None else op("LessOrEqual",op("Sub",own,own_best),const(tie_epsilon,np.float32))
    eligible=op("And",mask,own_mask)
    action=op("ReduceMin",op("Where",eligible,ids,const(np.iinfo(np.int64).max,np.int64)),out="action",keepdims=0)
    op("Cast",op("Equal",ids,action),out="active_probs",to=T.FLOAT)
    op("Unsqueeze",top,ax0,out="value")
    op("Identity",ids,out="active_action_ids_out")
    outputs=[H.make_tensor_value_info("action",T.INT64,[]),
             H.make_tensor_value_info("active_probs",T.FLOAT,["A"]),
             H.make_tensor_value_info("value",T.FLOAT,[1]),
             H.make_tensor_value_info("active_action_ids_out",T.INT64,["A"])]
    proto=H.make_model(H.make_graph(nodes,"G001_V15",inputs,outputs,weights),
                       producer_name="VCMI-NeuralAI/G001",opset_imports=[H.make_opsetid("",18)],ir_version=9)
    H.set_model_props(proto,{"version":"15","side":"0","node_order":json.dumps(kinds),
        "edge_order":json.dumps([ast.literal_eval(k) for k in rels]),
        "g001_checkpoint_sha256":MODEL_SHA,"policy":"G001 deterministic lexicographic"})
    onnx.checker.check_model(proto,full_check=True)
    return proto

def pack(g,model):
    require(set(g["nodes"])==set(model.ns),"node schema")
    feed={}
    for k in model.kinds:
        arr=np.asarray(g["nodes"][k],dtype=np.float32)
        require(arr.ndim==2 and arr.shape[1]==model.ns[k] and len(arr)>0 and np.isfinite(arr).all(),"node shape")
        feed["x_"+k]=arr
    emax=max(model.es.values())
    idx=[];attrs=[];lengths=[]
    for k,v in g["edges"].items():
        require(k in model.es or not v["index"][0],"untrained relation "+k)
    for k in model.rels:
        v=g["edges"].get(k,{"index":[[],[]],"attrs":[]})
        src,_,dst=ast.literal_eval(k)
        i=np.asarray(v["index"],dtype=np.int64)
        require(i.ndim==2 and i.shape[0]==2,"edge index shape")
        n=i.shape[1]
        e=np.asarray(v["attrs"],np.float32).reshape(n,model.es[k])
        require(np.isfinite(e).all(),"edge finite")
        require((i[0]>=0).all() and (i[0]<len(feed["x_"+src])).all() and (i[1]>=0).all() and (i[1]<len(feed["x_"+dst])).all(),"edge endpoints")
        padded=np.zeros((n,emax),np.float32);padded[:,:model.es[k]]=e
        idx.append(i);attrs.append(padded);lengths.append(n)
    ids=np.asarray(g["active_action_ids"],dtype=np.int64)
    require(ids.ndim==1 and len(ids)>0 and len(set(ids))==len(ids) and (ids>=0).all() and (ids<len(feed["x_Action"])).all(),"legal IDs")
    feed.update(edge_index_flat=np.concatenate(idx,axis=1),edge_attr_flat=np.concatenate(attrs,axis=0),edge_lengths=np.array(lengths,np.int32),active_action_ids=ids)
    return feed

def session(proto):
    opt=ort.SessionOptions();opt.intra_op_num_threads=1;opt.inter_op_num_threads=1
    return ort.InferenceSession(proto.SerializeToString(),sess_options=opt,providers=["CPUExecutionProvider"])

def find_exact(base,pattern,sha):
    paths=[p for p in base.glob(pattern) if digest(p)==sha]
    require(len(paths)==1,"expected one exact file "+pattern)
    return paths[0]

def main():
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);a=p.parse_args()
    base=a.root.resolve()/"data/learning031"
    ck=find_exact(base,"G001-*/G001.pt",MODEL_SHA)
    rp=find_exact(base,"G001B-*/report.json",BATTLE_REPORT_SHA)
    original=json.loads(rp.read_text())
    require(original["status"]=="NATIVE_PILOT_COMPLETE" and original["checkpoint_unchanged"] is True and original["original_data_unchanged"] is True,"G001B provenance")
    require(original["model_sha256"]==MODEL_SHA and len(original["rows"])==26,"G001B report")
    torch.set_num_threads(1);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
    model=load(ck)
    out=base/("G001C-"+time.strftime("%Y%m%dT%H%M%SZ",time.gmtime())+"-"+str(__import__("os").getpid()))
    out.mkdir(exist_ok=False)
    report={"schema":1,"experiment":"G001C","status":"FAILED","checkpoint_sha256":MODEL_SHA,"source_report_sha256":BATTLE_REPORT_SHA,"task_commit":subprocess.check_output(["git","-C",str(HERE),"rev-parse","HEAD"],text=True).strip(),"training_performed":False,"side":"attacker","new_battles":0,"torch":str(torch.__version__),"onnx":onnx.__version__,"onnxruntime":ort.__version__,"numpy":np.__version__,"checked_decisions":0,"checked_graph_variants":0,"max_abs_score_error":0.0}
    candidate=out/"candidate.onnx"
    rc=1
    try:
        proto=export(model)
        onnx.save(proto,candidate)
        native=session(proto)
        require([i.name for i in native.get_inputs()]==["x_"+k for k in model.kinds]+["edge_index_flat","edge_attr_flat","edge_lengths","active_action_ids"],"native input ABI")
        require([o.name for o in native.get_outputs()]==list(NAMES),"native output ABI")
        debug=onnx.ModelProto();debug.CopyFrom(proto)
        debug.graph.output.append(H.make_tensor_value_info("g001_scores",T.FLOAT,["A",6]))
        oracle=session(debug)
        battles=[r for r in original["rows"] if r["policy"]=="G001"]
        require(len(battles)==10 and sum(r["steps"] for r in battles)==196,"reference count")
        for r in battles:
            path=rp.parent/f"seed-{r['seed']}"/r["tag"]/"battle"
            require(r["status"]=="PASS" and r["completion"]=="terminal","reference battle")
            require(verify_stream(path)==r["canonical_evidence"],"frame evidence")
            trace=[json.loads(line) for line in (path/"trace.jsonl").read_text().splitlines()]
            require(len(trace)==3+2*r["steps"] and trace[0]["model_sha256"]==MODEL_SHA,"trace metadata")
            require(trace[1]["sha256"]==r["initial"] and trace[-1]["final_sha256"]==r["final"],"trace endpoints")
            with gzip.open(path/"observations.jsonl.gz","rb") as f,gzip.open(path/"observations-raw.jsonl.gz","rb") as raw:
                for decision in trace[2:-1:2]:
                    normal=json.loads(f.readline());uncanon=json.loads(raw.readline())
                    require(normal["active_action_ids"]==decision["legal_ids"]==uncanon["active_action_ids"],"legal list")
                    x=tensorize(normal,model.ns,model.es)
                    with torch.no_grad():truth=model(x)
                    want=int(x[2][best(truth,x[2])])
                    require(want==decision["chosen"],"reference PyTorch decision")
                    for label,g in (("canonical",normal),("raw",uncanon)):
                        feed=pack(g,model)
                        action,prob,value,ids=native.run(None,feed)
                        scores=oracle.run(["g001_scores"],feed)[0]
                        require(scores.shape==tuple(truth.shape) and np.isfinite(scores).all(),"ONNX score shape")
                        error=float(np.max(np.abs(scores-truth.numpy())))
                        report["max_abs_score_error"]=max(report["max_abs_score_error"],error)
                        require(np.allclose(scores,truth.numpy(),atol=2e-5,rtol=2e-4),"ONNX score mismatch")
                        require(action.shape==() and action.dtype==np.int64 and int(action)==want,"ONNX action mismatch: "+str((r["seed"],r["tag"],decision["step"],label,want,int(action))))
                        require(np.array_equal(ids,feed["active_action_ids"]) and prob.dtype==np.float32 and np.array_equal(prob,(ids==want).astype(np.float32)) and value.shape==(1,) and np.isfinite(value).all(),"native output contract")
                        report["checked_graph_variants"]+=1
                    report["checked_decisions"]+=1
                require(bool(f.readline()) and not f.read(1) and bool(raw.readline()) and not raw.read(1),"frame coverage")
            print("ONNX_BATTLE_PASS",r["seed"],r["tag"],report["checked_decisions"],"/196",flush=True)
        require(report["checked_decisions"]==196 and report["checked_graph_variants"]==392,"parity coverage")
        require(digest(ck)==MODEL_SHA and digest(rp)==BATTLE_REPORT_SHA,"source changed")
        final=out/"G001-attacker.onnx";candidate.replace(final)
        report.update(status="ONNX_PARITY_COMPLETE",onnx_sha256=digest(final),onnx_file=final.name,model_bytes=final.stat().st_size)
        rc=0
    except Exception as e:
        import traceback
        traceback.print_exc()
        report.update(error_type=type(e).__name__,error=str(e))
    (out/"report.json").write_text(json.dumps(report,indent=2,sort_keys=True,allow_nan=False)+"\n")
    print("G001C_RESULT",json.dumps(report,ensure_ascii=False),flush=True)
    print("REPORT",out/"report.json",flush=True)
    return rc
if __name__=="__main__":raise SystemExit(main())
