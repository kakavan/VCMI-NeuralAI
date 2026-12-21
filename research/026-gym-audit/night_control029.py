"""Strict full-control divergence diagnosis; never accepts a divergent control."""
import json
from pathlib import Path


def verify_control(verify, validate, path, spec, reference, action, seed, policy, control):
    try:
        return verify(path,spec,reference,action,seed,policy,control),None
    except RuntimeError as exc:
        if not control or str(exc)!="full baseline control changed":
            raise
    if seed!=spec["seed"] or policy!="attack_first" or action!=reference[2+2*(spec["step"]-1)]["chosen"]:
        raise ValueError("unexpected control parameters")
    # Independently validate the complete control, including every graph and action.
    checked=validate(path,"gym/ml-mini.vmap","StupidAI","attack_first",seed,{},spec["target"])
    actual=checked["fingerprint"]
    if actual==spec["fingerprint"]:
        raise ValueError("no full-control divergence")
    # Diagnostic only: run the remaining dataset checks with the observed
    # fingerprint. The caller must quarantine, not accept, this result.
    verified=verify(path,dict(spec,fingerprint=actual),reference,action,seed,policy,True)
    if verified["fingerprint"]!=actual:
        raise ValueError("inconsistent control fingerprint")
    rows=[json.loads(line) for line in (Path(path)/"trace.jsonl").read_text().splitlines()]
    def stable(seq):
        seq=[dict(x) for x in seq]
        for k in ("wall_seconds","exit_strategy"):
            seq[-1].pop(k,None)
        return seq
    x,y=stable(reference),stable(rows)
    pos=2+2*(spec["step"]-1)
    if x[:pos+1]!=y[:pos+1] or set(x[-1])!=set(y[-1]):
        raise ValueError("control prefix or result schema changed")
    first=next((i for i,(a,b) in enumerate(zip(x,y)) if a!=b),min(len(x),len(y)))
    if first==len(x)==len(y) or first<=pos:
        raise ValueError("unverified full-control divergence")
    before=x[first] if first<len(x) else {}
    after=y[first] if first<len(y) else {}
    return None,{"schema":1,"category":"full_control_mismatch","step":before.get("step",after.get("step",spec["step"])),"branch_step":spec["step"],"expected_fingerprint":spec["fingerprint"],"actual_fingerprint":actual,"first_row":first,"expected_event":before.get("event"),"actual_event":after.get("event"),"different_fields":sorted(k for k in set(before)|set(after) if before.get(k)!=after.get(k)),"expected_completion":reference[-1]["status"],"actual_completion":verified["completion"]}
