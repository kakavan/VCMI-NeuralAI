"""NIGHT029R1: only explicitly diagnosed pre-root transition divergence is quarantineable."""
import json
import math
from pathlib import Path
import re

EXIT_MISMATCH=42
LIFECYCLE=("timeout","leftover_group","forced_cleanup","group_present_after_cleanup")

class Unrepeatable(Exception):
    def __init__(self,diagnostic):
        self.diagnostic=diagnostic
        super().__init__("pre-root transition mismatch")

def checked_mismatch(row,battle,reference,branch_step):
    # Unknown worker failures and incomplete diagnostics remain fatal.
    if row.get("returncode")!=EXIT_MISMATCH or any(row.get(k) is not False for k in LIFECYCLE):
        return None
    d=json.loads((battle/"prefix-mismatch.json").read_text())
    def require(ok,msg):
        if not ok:raise ValueError(msg)
    require(set(d)=={"schema","category","step","branch_step","expected","actual"} and d["schema"]==1 and d["category"]=="prefix_transition_mismatch","diagnostic schema")
    n=d["step"]
    require(type(n) is int and 1<=n<branch_step and d["branch_step"]==branch_step,"not pre-root")
    ref=[json.loads(l) for l in Path(reference).read_text().splitlines()]
    pos=2+2*(n-1)
    trace=[json.loads(l) for l in (battle/"trace.jsonl").read_text().splitlines()]
    require(len(trace)==pos+1 and trace==ref[:pos+1],"unverified prefix before divergence")
    def fields(r):
        return {k:r[k] for k in ("sha256","reward","terminated","truncated")}
    require(d["expected"]==fields(ref[pos+1]),"reference mismatch")
    for v in (d["expected"],d["actual"]):
        require(set(v)=={"sha256","reward","terminated","truncated"} and type(v["sha256"]) is str and re.fullmatch("[0-9a-f]{64}",v["sha256"]) is not None,"transition schema")
        require(type(v["reward"]) in (int,float) and math.isfinite(v["reward"]),"reward")
        require(type(v["terminated"]) is bool and type(v["truncated"]) is bool,"flags")
    require(d["actual"]!=d["expected"] or d["actual"]["terminated"] or d["actual"]["truncated"],"no mismatch")
    require(not (battle/"result.json").exists(),"unexpected completed result")
    return d

def systemic(quarantined,selected):
    # One isolated failure may be quarantined. Multiple failures in a small
    # tested subset or >=3 in one batch require investigation.
    return quarantined>=3 or (quarantined>=2 and quarantined*2>=selected)
