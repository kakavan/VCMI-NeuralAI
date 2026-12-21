"""029C: use actual rendered active-stack quantity, never infer it from AI Value."""
import re
from lesson_maps029 import require
CONTINUATION=(88301,88302)
CONT_POLICIES=("attack_first","retaliation_aware")
CAP=32
LAYOUTS=(1,3,5)
MAX_TOTAL=len(LAYOUTS)*(1+CAP*len(CONTINUATION)*len(CONT_POLICIES))

def active_quantity(text):
    # Source render_v15.cpp: active cells contain ESC[107m ESC[7m.
    # Preserve these sequences until after reading the active quantity.
    strip=lambda s:re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]","",s)
    rows=[line for line in text.splitlines() if strip(line.split("|",1)[0]).strip()=="Qty"]
    require(len(rows)==1,"quantity row missing/ambiguous")
    blocks=rows[0].split("|")
    require(len(blocks)==4,"quantity columns")
    pattern=r"\x1b\[107m\x1b\[7m\s*(\d+)\x1b\[0m"
    left=re.findall(pattern,blocks[1])
    right=re.findall(pattern,blocks[2])
    require(len(left)==1 and not right,"active stack marker missing or wrong side")
    q=int(left[0])
    require(q>0,"invalid active quantity")
    return q

def select_root(decisions,quantities):
    require(len(decisions)==len(quantities),"survey count")
    candidates=[]
    for d,q in zip(decisions,quantities):
        kinds=set(d["action_types"].values())
        if q==1 and 2<=len(d["legal_ids"])<=CAP and len(kinds)>=2:
            candidates.append(d)
    if not candidates:return None
    # Prefer a real attack/nonattack choice, otherwise earliest positional choice.
    return min(candidates,key=lambda d:(not bool(set(d["action_types"].values())&{3,4}),d["step"]))
