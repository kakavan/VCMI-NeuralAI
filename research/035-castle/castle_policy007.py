"""Neural coordinator with logged tactical exploration and bounded progress guard."""
import sys
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"033-learning"))
from castle_team007 import select,require
from castle_tactics007 import NAMES,INDEX,choose_progress

def decision(row,previous,seed,scores):
    z=np.asarray(scores,dtype=np.float32);f=np.asarray(row["tactical"],dtype=np.float32)
    ids=row["legal_ids"];kind={int(k):v for k,v in row["action_types"].items()}
    require(z.shape==(len(ids),10) and f.shape==(len(ids),len(NAMES)) and np.isfinite(z).all() and np.isfinite(f).all(),"forecast/tactic shape")
    action,explore=select(ids,kind,z,seed,row["side"],row["local_step"])
    guide=None
    if explore and (seed+row["side"]+row["local_step"])%2==0:
        i=(seed+row["local_step"])%5
        col=lambda k:f[:,INDEX[k]]
        ranks=[("mutual_support",col("near_ally_value")-col("melee_threat_value")-col("shoot_threat_value")),
               ("shooter_cover",col("shooter_cover_gain")),
               ("cheap_strike_followup",(1-col("cheap_attacker_ratio"))*col("target_value")*col("potential_followup_allies")),
               ("wait_tempo",col("wait_tempo")),
               ("shooter_block",col("enemy_shooter_blocks"))]
        label,v=ranks[i]
        allowed=(2,3) if i in (0,1,4) else (3,) if i==2 else (0,)
        candidates=[j for j,a in enumerate(ids) if kind[a] in allowed and v[j]>0]
        if candidates:
            action=ids[max(candidates,key=lambda j:(float(v[j]),float(z[j,8]),-float(z[j,9]),-ids[j]))];guide=label
    guard=False
    if row["round"]>=18 or (len(previous)>=8 and all(r["values"]==row["values"] for r in previous[-8:])):
        p=choose_progress(ids,kind,f,z)
        if p is not None:
            action=p;guard=True;guide=None
    return int(action),explore,guard,guide

def validate_decision(row,previous,seed,sha,forced=None):
    require(row["model_sha256"]==sha,"decision checkpoint")
    a,e,g,h=decision(row,previous,seed,row["forecast"])
    require((a,e,g,h)==(row["policy_choice"],row["explore"],row["inactivity_guard"],row["tactic_guide"]),"decision recomputation")
    require(row["chosen"]==(a if forced is None else forced),"executed choice")
