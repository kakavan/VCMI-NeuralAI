"""Bounded overnight scheduler. No model-produced code or commands."""
MODES=("attack","wait","guard")
WIDTH=8
SEED_START=2900001
CAP=32

def allowed_modes(index):
    # Every block of four reserves one attack, one wait, one controlled guard.
    # Fourth batch can be chosen by Qwen; coverage never disappears.
    return (MODES[index%4],) if index%4<3 else MODES

def choose_mode(index,proposal):
    allowed=allowed_modes(index)
    return proposal if proposal in allowed else allowed[0]

def select_root(rows,mode,seed):
    if mode not in ("attack","wait"):raise ValueError("root mode")
    candidates=[]
    for d in rows[2:-1:2]:
        kinds=set(d["action_types"].values())
        if not 2<=len(d["legal_ids"])<=CAP:continue
        if mode=="attack" and not (kinds&{3,4} and kinds&{0,1,2}):continue
        if mode=="wait" and not (0 in kinds and len(kinds)>1):continue
        candidates.append(d)
    if not candidates:return None
    # Deterministic varied step selection, not best outcome selection.
    return candidates[seed%len(candidates)]

def model_choice(obj,allowed):
    if type(obj) is not dict or set(obj)!={"next_mode","reason"}:raise ValueError("model schema")
    if obj["next_mode"] not in allowed:raise ValueError("model mode")
    if type(obj["reason"]) is not str or not 1<=len(obj["reason"])<=1000:raise ValueError("model reason")
    return obj["next_mode"],obj["reason"]
