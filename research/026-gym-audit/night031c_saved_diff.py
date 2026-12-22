#!/usr/bin/env python3
"""Read-only follow-up on the actual remaining NIGHT031B divergence."""
import argparse
from collections import Counter
import json
from pathlib import Path
from canonical031 import normalize, verify_stream, normalized_archive_trace, digest
from night031_edge_audit import canonical, frame, edge_records, inspect

REPORT_SHA="59c9870420fe91d6ec81b21ac808bc6273ecda2e2ded4d919edb63d427780d38"

def require(ok,msg):
    if not ok:raise ValueError(msg)

def walk(a,b,p="$"):
    if type(a) is type(b) and isinstance(a,dict):
        for k in sorted(a.keys()|b.keys()):
            if k not in a or k not in b:
                yield [p+"."+k,"present" if k in a else "missing","present" if k in b else "missing"]
            else:yield from walk(a[k],b[k],p+"."+k)
    elif type(a) is type(b) and isinstance(a,list):
        if len(a)!=len(b):yield [p+".length",len(a),len(b)]
        for i,(x,y) in enumerate(zip(a,b)):yield from walk(x,y,f"{p}[{i}]")
    elif type(a) is not type(b) or a!=b:yield [p,str(a)[:96],str(b)[:96]]

def compare(a,b):
    # This is diagnostic only: never accepts a different graph.
    changes=list(walk(a,b))
    sections=Counter(p.split("[",1)[0] for p,_,_ in changes)
    relations=[]
    for k in sorted(a["edges"].keys()|b["edges"].keys()):
        x,y=a["edges"].get(k),b["edges"].get(k)
        if canonical(x)==canonical(y):continue
        row={"relation":k,"classification":"other"}
        if x is not None and y is not None:
            try:
                cx,cy=edge_records(x),edge_records(y)
            except (ValueError,TypeError,KeyError):
                row["classification"]="unclassified_shape"
            else:
                rest=lambda v:{k:t for k,t in v.items() if k not in ("index","attrs")}
                row.update(classification="order_only_candidate" if cx==cy and canonical(rest(x))==canonical(rest(y)) else "different_records_or_metadata",
                           missing=sum((cx-cy).values()),added=sum((cy-cx).values()),
                           missing_sample=list((cx-cy).items())[:3],added_sample=list((cy-cx).items())[:3])
        relations.append(row)
    return {"equal":canonical(a)==canonical(b),"different_fields":len(changes),"sections":dict(sections),"sample":changes[:32],"relations":relations}

def rows(path):
    return [json.loads(l) for l in (path/"trace.jsonl").read_text().splitlines()]

def normal_frame(path,i,expected):
    h,obj=frame(path,i)
    require(h==expected,"unexpected frame hash: "+str(path))
    return json.loads(normalize(canonical(obj).encode()))

def emit(tag,obj):
    print(tag,json.dumps(obj,ensure_ascii=False,sort_keys=True,allow_nan=False),flush=True)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--root",type=Path,required=True)
    a=p.parse_args()
    base=a.root/"data"
    candidates=[f.parent for f in (base/"gym026").glob("031B-*/report.json") if digest(f.read_bytes())==REPORT_SHA]
    require(len(candidates)==1,"expected exactly one matching 031B report; inspect data/gym026/031B-*")
    run=candidates[0]
    old=base/"night029/20261221T204118Z-1154687/batch-000002/seed-2900022/baseline/battle"
    w1=run/"width-1/seed-2900022/baseline/battle"
    w8=run/"width-8/seed-2900022/baseline/battle"
    ctl=run/"width-8/seed-2900022/control/battle"
    diag=json.loads((ctl.parent/"supervisor.json").read_text())["diagnostic"]
    require(diag["category"]=="prefix_transition_mismatch" and diag["step"]==13,"unexpected 031B diagnostic")
    require(diag["expected"]["reward"]==71 and diag["actual"]["reward"]==68,"unexpected reward")
    for path in (w1,w8,ctl):
        emit("EVIDENCE",{"path":str(path),**verify_stream(path,diag if path==ctl else None)})
    archived=normalized_archive_trace(old)
    raw_old=rows(old)
    paths={"width1":w1,"width8":w8,"control8":ctl,"archive":old}
    traces={k:rows(v) for k,v in paths.items()}
    for i in (12,13):
        values={}
        for name,path in paths.items():
            pos=2*i+1
            h=diag["actual"]["sha256"] if name=="control8" and i==13 else traces[name][pos]["sha256"]
            values[name]=normal_frame(path,i,h)
        for x,y in (("archive","width8"),("width1","width8"),("width1","control8")):
            emit("FRAME_COMPARE",{"step":i,"left":x,"right":y,**compare(values[x],values[y])})
    for name,trace in traces.items():
        d=trace[26]
        require(d["event"]=="decision" and d["step"]==13,"decision indexing")
        t=diag["actual"] if name=="control8" else trace[27]
        emit("TRANSITION13",{"case":name,"chosen":d["chosen"],"action_type":d["action_types"][str(d["chosen"])],
                             "legal_count":len(d["legal_ids"]),"reward":t["reward"],"terminated":t["terminated"],"truncated":t["truncated"]})
    lane=base/"night029/20261221T232415Z-1501447/batch-000004/seed-2900214"
    case=lane/"a421-attack_first-s88202"
    prior=json.loads((case/"supervisor.json").read_text())["diagnostic"]
    info=inspect(lane,case,prior)
    require(info["frame"]==2,"unexpected 2900214 frame")
    x=normal_frame(lane/"baseline/battle",2,prior["expected"]["sha256"])
    y=normal_frame(case/"battle",2,prior["actual"]["sha256"])
    emit("OLD_2900214",compare(x,y))
    print("READ_ONLY_031C_COMPLETE",flush=True)
if __name__=="__main__":main()
