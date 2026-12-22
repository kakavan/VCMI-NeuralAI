#!/usr/bin/env python3
"""Read-only classification of saved replay mismatch frames; no acceptance changes."""
import argparse
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path

REL = "('Unit', 'IsShotBy', 'Action')"

def canonical(obj):
    return json.dumps(obj,sort_keys=True,ensure_ascii=False,allow_nan=False,separators=(",",":"))

def frame(path,idx):
    if type(idx) is not int or idx<0:raise ValueError("invalid frame index")
    with gzip.open(path/"observations.jsonl.gz","rb") as f:
        for i,line in enumerate(f):
            if i==idx:
                if not line.endswith(b"\n"):raise ValueError("truncated frame")
                raw=line[:-1]
                return hashlib.sha256(raw).hexdigest(),json.loads(raw)
    raise ValueError("missing frame "+str(idx))

def edge_records(relation):
    index=relation["index"]
    attrs=relation["attrs"]
    if len(index)!=2 or len(index[0])!=len(index[1]) or len(index[0])!=len(attrs):
        raise ValueError("edge shape")
    return Counter(canonical([u,v,a]) for u,v,a in zip(index[0],index[1],attrs))

def classify(a,b):
    # Compare everything other than the exact IsShotBy edge list byte-canonically.
    # Preserve multiplicity, direction, action IDs and paired attributes.
    if canonical(a)==canonical(b):return {"category":"identical"}
    ea,eb=a["edges"],b["edges"]
    if REL not in ea or REL not in eb:return {"category":"other_difference"}
    ra,rb=ea[REL],eb[REL]
    ca,cb=edge_records(ra),edge_records(rb)
    def remaining(obj):
        out=dict(obj)
        out["edges"]=dict(obj["edges"])
        out["edges"][REL]={k:v for k,v in obj["edges"][REL].items() if k not in ("index","attrs")}
        return canonical(out)
    rest_equal=remaining(a)==remaining(b)
    missing=ca-cb
    added=cb-ca
    return {"category":"edge_order_only" if rest_equal and ca==cb else "semantic_or_other_difference",
            "other_fields_equal":rest_equal,
            "edge_records_expected":sum(ca.values()),"edge_records_actual":sum(cb.values()),
            "missing_count":sum(missing.values()),"added_count":sum(added.values()),
            "missing_sample":list(missing.items())[:5],"added_sample":list(added.items())[:5]}

def trace_hash(path,idx):
    rows=[json.loads(line) for line in (path/"trace.jsonl").read_text().splitlines()]
    return rows[1 if idx==0 else 2*idx+1]["sha256"]

def inspect(lane,case,diag):
    baseline=lane/"baseline"/"battle"
    actual=case/"battle"
    category=diag["category"]
    if category=="initial_state_mismatch":idx=0
    elif category=="prefix_transition_mismatch":idx=diag["step"]
    elif category=="full_control_mismatch":
        idx=(diag["first_row"]-1)//2
    else:raise ValueError("unknown diagnostic "+category)
    ha,a=frame(baseline,idx)
    hb,b=frame(actual,idx)
    if category=="full_control_mismatch":
        expected=trace_hash(baseline,idx)
        observed=trace_hash(actual,idx)
    else:
        expected=diag["expected"]["sha256"]
        observed=diag["actual"]["sha256"]
    if ha!=expected or hb!=observed:raise ValueError("saved hash does not match diagnostic/trace")
    return {"lane":str(lane),"job":case.name,"original_category":category,"frame":idx,
            "expected_sha256":ha,"actual_sha256":hb,**classify(a,b)}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--base",type=Path,required=True)
    a=p.parse_args()
    if not a.base.is_dir():raise ValueError("missing data root")
    counts=Counter()
    for path in sorted(a.base.glob("*/batch-*/**/lane.json")):
        lane=path.parent
        obj=json.loads(path.read_text())
        if obj["status"]!="quarantined":continue
        found=0
        for sup in sorted(lane.glob("*/supervisor.json")):
            row=json.loads(sup.read_text())
            if row["status"]!="QUARANTINED":continue
            found+=1
            r=inspect(lane,sup.parent,row["diagnostic"])
            counts[r["category"]]+=1
            print("FRAME",canonical(r),flush=True)
        if not found:raise ValueError("quarantine evidence missing: "+str(lane))
    if not counts:raise ValueError("no quarantine frames found")
    print("SUMMARY",canonical(dict(counts)),flush=True)
    print("READ_ONLY_AUDIT_COMPLETE",flush=True)

if __name__=="__main__":main()
