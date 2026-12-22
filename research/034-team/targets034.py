"""Specialist targets from audited NIGHT032 root intervals (not exact hit attribution)."""
import math
from statistics import mean

ROLES=("MOVE","ATTACK","DEFENSE","TEAM")
def require(ok,msg):
    if not ok:raise ValueError(msg)

def interval_losses(summary,root,steps):
    require(type(root) is int and root>=1 and type(steps) is int and steps>=root,"interval bounds")
    end=max(summary["last_observation_by_round"].values(),key=lambda z:z["step"])
    require(end["step"]==steps,"terminal interval coverage")
    def pair(z):
        v=z["loss_pct_initial"]
        require(len(v)==2 and all(type(x) in (int,float) and math.isfinite(x) for x in v),"interval values")
        return tuple(x/100 for x in v)
    out={}
    for h in (1,3,5):
        t=root-1+h
        cp=summary["checkpoints"].get(str(h))
        if t<=steps:
            require(cp is not None and cp["step"]==t,"checkpoint coverage")
            out[h]=pair(cp)
        else:
            require(cp is None,"checkpoint beyond terminal")
            out[h]=pair(end)
    return out

def role_values(kind,windows):
    o1,e1=windows[1];o3,e3=windows[3];o5,e5=windows[5]
    return {"MOVE":([e3,o3],kind in (0,1,2)),
            "ATTACK":([e1,o1],kind in (3,4)),
            "DEFENSE":([o1,o3],True),
            "TEAM":([e5-e1,o5-o1],True)}

def make_targets(r,policies):
    lab=r["label"];tempo=r["tempo"];steps=r["branch_steps"]
    expected={}
    for a in lab["labels"]:
        for p in policies:
            for o in a["by_policy"][p]["outcomes"]:
                k=(a["action"],p,o["seed"])
                require(k not in expected,"duplicate outcome")
                expected[k]=(a["type"],o)
    got={}
    for z in tempo["alternatives"]:
        k=(z["action"],z["policy"],z["seed"])
        require(k in expected and k not in got,"tempo alternative join")
        kind,o=expected[k]
        require(z["fingerprint"]==o["trace_fingerprint"] and z["root_action"]["next_action_type"]==kind,"tempo action/fingerprint")
        require(len(z["terminal_net_loss_pct"])==2 and all(math.isclose(x,y,abs_tol=1e-8,rel_tol=0) for x,y in zip(z["terminal_net_loss_pct"],(o["own_loss_pct"],o["enemy_loss_pct"]))),"terminal join")
        tag=f"a{k[0]}-{k[1]}-s{k[2]}"
        got[k]=role_values(kind,interval_losses(z["summary"],lab["step"],steps[tag]))
    require(set(got)==set(expected),"tempo coverage")
    result={role:{"y":[],"mask":[]} for role in ROLES}
    for a in lab["labels"]:
        rows=[v for k,v in got.items() if k[0]==a["action"]]
        require(len(rows)==4,"four continuations")
        for role in ROLES:
            values=[z[role] for z in rows]
            require(len({x[1] for x in values})==1,"mask consistency")
            result[role]["y"].append([mean(x[0][j] for x in values) for j in (0,1)])
            result[role]["mask"].append(values[0][1])
    return result
