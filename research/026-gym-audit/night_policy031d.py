"""NIGHT030: coverage-balanced position families; no generated code."""
import gzip
import json
from pathlib import Path
from night_policy029 import WIDTH, SEED_START, model_choice
from tactical_policy028 import features
from canonical031 import normalize, digest

MODES=("shoot","early","target","retaliation","late","wait","attack","guard")
CAP=64
RULES={
    "shoot":"legal SHOOT at root; all legal alternatives",
    "early":"decision 1..5, all legal alternatives",
    "target":"at least two distinct primary enemy targets",
    "retaliation":"melee with predicted attacker HP loss; candidate, not proven retaliation",
    "late":"decision >=10, all legal alternatives",
    "wait":"WAIT and another action type",
    "attack":"attack and nonattack alternatives",
    "guard":"existing fixed paired guard maps; not a training-label generator",
}

def record_outcomes(d,f):
    out=d.setdefault("outcomes",{"guard_pairs":0,"guard_enemy_gain":0,"guard_enemy_equal":0,"guard_enemy_worse":0,"guard_own_loss_diff_sum":0.0,"exploratory_roots":0,"exploratory_gain_sum_pp":0.0})
    if f["mode"]=="guard":
        for lane in f["lanes"]:
            if not lane.get("complete"):continue
            out["guard_pairs"]+=1
            delta=lane["enemy_diff_pct"]
            out["guard_enemy_gain"]+=int(delta>1e-9)
            out["guard_enemy_equal"]+=int(abs(delta)<=1e-9)
            out["guard_enemy_worse"]+=int(delta< -1e-9)
            out["guard_own_loss_diff_sum"]+=lane["own_diff_pct"]
    for root in f.get("tempo",{}).get("roots",[]):
        out["exploratory_roots"]+=1
        out["exploratory_gain_sum_pp"]+=root["gain_enemy_pp"]

def history(base):
    old={};new={m:{"batches":0,"roots":0,"actions":0,"battles":0,"excluded":0,"quarantined":0,"types":[0]*5} for m in MODES}
    seen=set()
    for path in sorted(Path(base).glob("*/batch-*/report.json")):
        r=json.loads(path.read_text())
        f=r["facts"]
        if f["status"]!="PASS":continue
        dst=new if r["experiment"] in ("NIGHT030","NIGHT031D") else old
        m=f["mode"]
        d=dst.setdefault(m,{"batches":0,"roots":0,"actions":0,"battles":0,"excluded":0,"quarantined":0,"types":[0]*5})
        d["batches"]+=1
        for k,source in (("roots","complete_roots"),("actions","labeled_actions"),("battles","battles"),("excluded","excluded"),("quarantined","quarantined_roots")):
            d[k]+=f.get(source,0)
        for t in range(5):d["types"][t]+=f["action_types"].get(str(t),0)
        record_outcomes(d,f)
        for lane in f["lanes"]:
            if lane.get("initial"):
                # Rehash the original first frame before comparing across schemas.
                battle=path.parent/f"seed-{lane['seed']}"/"baseline"/"battle"
                with gzip.open(battle/"observations.jsonl.gz","rb") as stream:
                    raw=stream.readline()
                if not raw.endswith(b"\n") or digest(raw[:-1])!=lane["initial"]:
                    raise ValueError("historical initial frame hash mismatch "+str(battle))
                seen.add(digest(normalize(raw[:-1])))
    return old,new,seen

def allowed_modes(counts):
    # Every family gets a chance before a more-tested family is repeated.
    # Visits, not successful roots, determine fairness so sparse classes cannot starve others.
    low=min(counts[m]["batches"] for m in MODES)
    return tuple(m for m in MODES if counts[m]["batches"]==low)

def choose_mode(counts,proposal):
    allowed=allowed_modes(counts)
    return proposal if proposal in allowed else allowed[0]

def select_root(rows,mode,seed,refpath):
    if mode not in MODES or mode=="guard":raise ValueError("root mode")
    candidates=[]
    for d in rows[2:-1:2]:
        kinds=set(d["action_types"].values())
        cap=CAP if mode in ("shoot","early") else 32
        if not 2<=len(d["legal_ids"])<=cap:continue
        if mode=="shoot" and 4 not in kinds:continue
        if mode=="early" and d["step"]>5:continue
        if mode=="late" and d["step"]<10:continue
        if mode=="wait" and not (0 in kinds and len(kinds)>1):continue
        if mode=="attack" and not (kinds&{3,4} and kinds&{0,1,2}):continue
        if mode in ("target","retaliation") and not kinds&{3,4}:continue
        candidates.append(d)
    if mode in ("target","retaliation") and candidates:
        bystep={d["step"]:d for d in candidates}
        candidates=[]
        with gzip.open(Path(refpath)/"observations.jsonl.gz","rb") as f:
            for n,line in enumerate(f,1):
                d=bystep.get(n)
                if d is None:continue
                kind={int(k):v for k,v in d["action_types"].items()}
                fs=features(json.loads(line),d["legal_ids"],kind)
                if mode=="target" and len({x["target"] for x in fs.values()})>=2:candidates.append(d)
                if mode=="retaliation" and any(kind[a]==3 and x["attacker_self_hp"]>0 for a,x in fs.items()):candidates.append(d)
    return candidates[seed%len(candidates)] if candidates else None
