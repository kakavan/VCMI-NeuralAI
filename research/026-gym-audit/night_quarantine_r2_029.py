"""NIGHT029R2: accept only verified initial observation divergence or R1 transition divergence."""
import gzip
import hashlib
import json
from pathlib import Path
from night_quarantine029 import EXIT_MISMATCH, LIFECYCLE, Unrepeatable, systemic
from night_quarantine029 import checked_mismatch as check_transition

def require(ok,msg):
    if not ok:raise ValueError(msg)

def first_frame(path,expected_hash,only=False):
    with gzip.open(path/"observations.jsonl.gz","rb") as f:
        line=f.readline()
        require(line.endswith(b"\n"),"incomplete initial observation")
        require(hashlib.sha256(line[:-1]).hexdigest()==expected_hash,"initial observation hash mismatch")
        if only:require(not f.read(1),"unexpected additional frame")
    obs=json.loads(line)
    ids=obs["active_action_ids"]
    require(type(ids) is list and bool(ids) and all(type(i) is int and 0<=i<len(obs["nodes"]["Action"]) for i in ids) and len(ids)==len(set(ids)),"invalid initial action IDs")
    return ids

def checked_mismatch(row,battle,reference,branch_step):
    if row.get("returncode")!=EXIT_MISMATCH or any(row.get(k) is not False for k in LIFECYCLE):return None
    d=json.loads((battle/"prefix-mismatch.json").read_text())
    if d.get("category")=="prefix_transition_mismatch":
        return check_transition(row,battle,reference,branch_step)
    require(set(d)=={"schema","category","step","branch_step","expected","actual"} and d["schema"]==2 and d["category"]=="initial_state_mismatch","diagnostic schema")
    require(type(branch_step) is int and branch_step>=1 and type(d["step"]) is int and d["step"]==1 and d["branch_step"]==branch_step,"invalid initial divergence step")
    reference=Path(reference)
    ref=[json.loads(l) for l in reference.read_text().splitlines()]
    trace=[json.loads(l) for l in (battle/"trace.jsonl").read_text().splitlines()]
    require(len(trace)==2 and len(ref)>=3 and trace[0]==ref[0] and ref[0]["event"]=="start","reference metadata mismatch")
    require(trace[1]["event"]==ref[1]["event"]=="initial" and ref[2]["event"]=="decision" and ref[2]["step"]==1,"trace boundary")
    expected=ref[1]["sha256"]
    actual=trace[1]["sha256"]
    require(ref[2]["sha256"]==expected and actual!=expected,"not a divergent initial graph")
    require(set(d["expected"])==set(d["actual"])=={"sha256","legal_ids"},"diagnostic fields")
    require(d["expected"]["sha256"]==expected and d["actual"]["sha256"]==actual,"diagnostic hash mismatch")
    require(first_frame(reference.parent,expected)==ref[2]["legal_ids"]==d["expected"]["legal_ids"],"reference legal IDs")
    require(first_frame(battle,actual,True)==d["actual"]["legal_ids"],"actual legal IDs")
    require(not (battle/"result.json").exists(),"unexpected completed result")
    return d
