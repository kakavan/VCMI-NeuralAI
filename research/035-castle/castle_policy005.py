"""Neural policy and an explicit, logged inactivity guard."""
import sys
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"033-learning"))
from castle_team005 import select,require

def decision(row,previous,seed,scores):
    z=np.asarray(scores,dtype=np.float32)
    ids=row["legal_ids"];kind={int(k):v for k,v in row["action_types"].items()}
    require(z.shape==(len(ids),10) and np.isfinite(z).all(),"forecast shape")
    action,explore=select(ids,kind,z,seed,row["side"],row["local_step"])
    guard=False
    if len(previous)>=12 and all(r["values"]==row["values"] for r in previous[-12:]):
        eligible=[i for i,a in enumerate(ids) if kind[a] in (3,4)]
        if not eligible:eligible=[i for i,a in enumerate(ids) if kind[a]==2]
        if eligible and action not in [ids[i] for i in eligible]:
            action=ids[max(eligible,key=lambda i:(float(z[i,8]),-float(z[i,9]),-ids[i]))]
            guard=True
    return int(action),explore,guard

def validate_decision(row,previous,seed,sha,forced=None):
    require(row["model_sha256"]==sha,"decision checkpoint")
    a,e,g=decision(row,previous,seed,row["forecast"])
    require((a,e,g)==(row["policy_choice"],row["explore"],row["inactivity_guard"]),"decision recomputation")
    require(row["chosen"]==(a if forced is None else forced),"executed choice")
