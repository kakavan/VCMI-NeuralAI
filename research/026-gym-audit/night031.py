"""NIGHT031: keep verified replay mismatches outside accepted observations."""
import gzip
import hashlib
import json
from pathlib import Path
from night_policy030 import MODES

def available(coverage, held):
    active = [m for m in MODES if m not in held]
    if not any(m != "guard" for m in active):
        return ()
    minimum = min(coverage[m]["batches"] for m in active)
    return tuple(m for m in active if coverage[m]["batches"] == minimum)

def select(options, proposal):
    return proposal if proposal in options else next(iter(options), None)

def classification(lanes, aborted, intact, systemic):
    if aborted or not intact or any(l["status"] not in ("PASS","excluded","quarantined","partial") for l in lanes):
        return "FAILED"
    if any(l["status"] == "partial" for l in lanes):
        return "STOPPED"
    return "ISOLATED" if systemic else "PASS"

def account(stats, facts):
    row=stats.setdefault(facts["mode"],dict(batches=0,selected=0,quarantined=0,systemic=0,
                                         categories={},replays={}))
    row["batches"]+=1
    row["selected"]+=facts["selected_roots"]
    row["quarantined"]+=facts["quarantined_roots"]
    row["systemic"]+=int(facts["systemic_failure"])
    for lane in facts["lanes"]:
        if lane["status"]=="quarantined":
            for key, value in (("categories",lane["reason"]),("replays",lane.get("retry","unavailable"))):
                row[key][value]=row[key].get(value,0)+1

def previous(base):
    stats={}
    held=set()
    for path in sorted(base.glob("*/batch-*/report.json")):
        report=json.loads(path.read_text())
        if report["experiment"] not in ("NIGHT030","NIGHT031"):
            continue
        f=report["facts"]
        account(stats,f)
        if f["systemic_failure"]:
            held.add(f["mode"])
        elif f["status"]=="PASS" and f["complete_roots"] and not f["quarantined_roots"]:
            held.discard(f["mode"])
    return stats,held

def separate(batch, lanes, status):
    for lane in lanes:
        if status!="PASS" or lane["status"]=="quarantined":
            path=batch/("seed-%s"%lane["seed"])
            dest=batch/"isolated"/path.name
            dest.parent.mkdir(exist_ok=True)
            path.rename(dest)
            lane["isolated_path"]=str(dest.relative_to(batch))
    return [r for l in lanes if "isolated_path" not in l for r in l["runs"]]

def retry_once(run, tag, original, unrepeatable):
    try:
        run("retry-"+tag)
    except unrepeatable as error:
        other=error.diagnostic
        return ("same_mismatch" if original==other else "different_mismatch"),other
    return "matched_on_retry",None

def frame(path,index):
    with gzip.open(path/"battle/observations.jsonl.gz","rb") as stream:
        for _ in range(index+1):
            raw=next(stream).rstrip(b"\n")
    return hashlib.sha256(raw).hexdigest(),json.loads(raw)

def differences(a,b,path="$"):
    if type(a) is type(b) and isinstance(a,dict):
        for k in sorted(a.keys()|b.keys()):
            if k not in a or k not in b:
                yield [path+"."+k,"missing" if k not in a else "present","missing" if k not in b else "present"]
            else:
                yield from differences(a[k],b[k],path+"."+k)
    elif type(a) is type(b) and isinstance(a,list):
        if len(a)!=len(b):
            yield [path+".length",len(a),len(b)]
        for i,(x,y) in enumerate(zip(a,b)):
            yield from differences(x,y,f"{path}[{i}]")
    elif type(a) is not type(b) or a!=b:
        yield [path,str(a)[:96],str(b)[:96]]

def compare(lane,case,diag):
    idx=0 if diag["category"]=="initial_state_mismatch" else diag["step"]
    left,a=frame(lane/"baseline",idx)
    right,b=frame(case,idx)
    report=dict(case=case.name,frame=idx,expected=left,actual=right)
    if "expected" in diag and (left!=diag["expected"]["sha256"] or right!=diag["actual"]["sha256"]):
        raise ValueError("saved frame digest mismatch")
    sample=[]
    n=0
    for change in differences(a,b):
        n+=1
        if n<=12:sample.append(change)
    report.update(changed_fields=n,sample=sample)
    return report

if __name__=="__main__":
    import sys
    for arg in sys.argv[1:]:
        lane=Path(arg)
        for p in sorted(lane.glob("*/supervisor.json")):
            row=json.loads(p.read_text())
            if row["status"]=="QUARANTINED":
                print(lane.name,json.dumps(compare(lane,p.parent,row["diagnostic"])))
