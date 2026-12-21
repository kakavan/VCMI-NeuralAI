#!/usr/bin/env python3
"""Read only local 028D1 evidence; verify graph/label alignment and outcomes."""
import argparse
import ast
import hashlib
import json
import math
from pathlib import Path
import statistics
import tarfile

HERE=Path(__file__).resolve().parent
APPROVED=json.loads((HERE/"028D1-approved-report.json").read_text())
POLICIES=tuple(APPROVED["continuation_policies"])
SEEDS=tuple(APPROVED["continuation_seeds"])
def require(ok,msg):
    if not ok: raise ValueError(msg)
def sha(raw): return hashlib.sha256(raw).hexdigest()
def digest(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""): h.update(chunk)
    return h.hexdigest()
def dump(path,obj):
    tmp=path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj,sort_keys=True,indent=2,allow_nan=False)+"\n")
    tmp.replace(path)
def graph_schema(g):
    ns=g["nodes"]
    require(set(ns)=={"Global","Player","Unit","Hex","Action"},"node kinds")
    sizes={}
    for k,rows in ns.items():
        require(isinstance(rows,list) and len(rows)>0 and len(rows[0])>0,"empty node kind "+k)
        width=len(rows[0])
        require(all(len(r)==width and all(type(x) in (int,float) and math.isfinite(x) for x in r) for r in rows),"node shape/finite "+k)
        sizes[k]=width
    relations={}
    for key,e in g["edges"].items():
        r=ast.literal_eval(key)
        require(type(r) is tuple and len(r)==3 and r[0] in ns and r[2] in ns and all(type(x) is str for x in r),"edge type")
        src,dst=e["index"]
        attr=e["attrs"]
        require(len(src)==len(dst)==len(attr),"edge shape")
        require(all(type(i) is int and 0<=i<len(ns[r[0]]) for i in src) and all(type(i) is int and 0<=i<len(ns[r[2]]) for i in dst),"edge bounds")
        width=len(attr[0]) if attr else None
        require(all(len(a)==width and all(type(x) in (int,float) and math.isfinite(x) for x in a) for a in attr),"edge attr shape/finite")
        relations[key]=width
    return sizes,relations
def audit(root):
    path=root/"archives"/APPROVED["archive_name"]
    require(digest(path)==APPROVED["archive_sha256"],"archive SHA mismatch")
    files={}
    supervisors=[]
    summary=None
    with tarfile.open(path,"r|gz") as t:
        for m in t:
            if not m.isfile(): continue
            if m.name=="results/summary.json":
                summary=json.load(t.extractfile(m))
            elif m.name.startswith("results/dataset/") and m.name.rsplit("/",1)[-1] in ("graph.json","labels.json","spec.json"):
                require(m.name not in files,"duplicate dataset file")
                files[m.name]=t.extractfile(m).read()
            elif m.name.endswith("/supervisor.json"):
                supervisors.append(json.load(t.extractfile(m)))
    require(summary is not None and summary["pass"] and summary["original_data_unchanged"],"summary gate")
    require(len(supervisors)==APPROVED["runs"] and all(r["status"]=="PASS" and r["completion"]=="terminal" for r in supervisors),"supervisors")
    require(sum(r["steps"] for r in supervisors)==APPROVED["decisions"] and sum(r["frames"] for r in supervisors)==APPROVED["frames"],"supervisor counts")
    keyed={}
    for r in supervisors:
        if r.get("control") is False:
            key=(r["id"],r["action"],r["continuation_policy"],r["continuation_seed"])
            require(key not in keyed,"duplicate rollout")
            keyed[key]=r
    require(len(keyed)==1196,"rollout inventory")
    states=[]
    used=set()
    node_schema=None
    edge_schema={}
    for meta in APPROVED["states"]:
        prefix="results/dataset/"+meta["id"]+"/"
        raw=files[prefix+"graph.json"]; raw_l=files[prefix+"labels.json"]
        require(sha(raw)==meta["state_sha256"] and sha(raw_l)==meta["label_sha256"],"root or label hash")
        g=json.loads(raw); lab=json.loads(raw_l); spec=json.loads(files[prefix+"spec.json"])
        for k in ("id","split","target","seed","step","state_sha256","initial_sha256","reference_fingerprint","baseline_action","legal_actions","complete"):
            require(lab[k]==meta[k],"label metadata "+k)
        require(spec["hash"]==meta["state_sha256"] and spec["fingerprint"]==meta["reference_fingerprint"],"spec")
        ids=g["active_action_ids"]
        require(len(ids)==len(set(ids))==meta["legal_actions"] and all(type(a) is int and 0<=a<len(g["nodes"]["Action"]) for a in ids),"legal set")
        require([a["action"] for a in lab["labels"]]==ids and meta["baseline_action"] in ids,"label order")
        ns,es=graph_schema(g)
        if node_schema is None: node_schema=ns
        require(ns==node_schema,"node schema drift")
        for k,w in es.items():
            if w is not None:
                require(k not in edge_schema or edge_schema[k]==w,"edge schema drift")
                edge_schema[k]=w
        counts={str(i):0 for i in range(5)}
        for a in lab["labels"]:
            counts[str(a["type"])]+=1
            require(set(a["by_policy"])==set(POLICIES),"policy coverage")
            for p in POLICIES:
                z=a["by_policy"][p]
                require(z["complete"] and z["terminal"]==len(SEEDS) and [o["seed"] for o in z["outcomes"]]==list(SEEDS),"terminal coverage")
                for o in z["outcomes"]:
                    k=(lab["id"],a["action"],p,o["seed"])
                    require(k not in used,"duplicate label"); used.add(k)
                    r=keyed[k]
                    for field in ("completion","enemy_loss_pct","own_loss_pct","win"):
                        require(o[field]==r[field],"outcome mismatch")
                    require(o["trace_fingerprint"]==r["fingerprint"],"fingerprint mismatch")
                    require(all(type(o[x]) in (int,float) and math.isfinite(o[x]) for x in ("enemy_loss_pct","own_loss_pct")),"nonfinite outcome")
                for k in ("enemy","own"):
                    require(math.isclose(z[k+"_mean_pct"],statistics.mean(o[k+"_loss_pct"] for o in z["outcomes"]),abs_tol=1e-10),"mean mismatch")
                require(z["wins"]==sum(o["win"] is True for o in z["outcomes"]),"wins mismatch")
        require(counts==meta["action_types"],"action type counts")
        states.append((g,lab))
    require(len(files)==45 and used==set(keyed),"dataset inventory")
    require(len({l["initial_sha256"] for _,l in states})==len({l["state_sha256"] for _,l in states})==15,"duplicate root")
    require(sum(l["split"]=="development" for _,l in states)==11 and sum(l["split"]=="validation" for _,l in states)==4,"split")
    return states,node_schema,edge_schema

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--root",type=Path,required=True)
    a=p.parse_args()
    states,ns,es=audit(a.root)
    print("DATASET_AUDIT_PASS",json.dumps({"positions":len(states),"actions":sum(l["legal_actions"] for _,l in states),"node_schema":ns,"edge_schema":es},sort_keys=True),flush=True)
