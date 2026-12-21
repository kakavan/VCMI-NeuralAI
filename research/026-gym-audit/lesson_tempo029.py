"""Read the pinned V15 renderer's per-slot observations, not guessed stack IDs."""
import re
from lesson_maps029 import render_quantities, require
ANSI=re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
ACTIVE=re.compile(r"\x1b\[107m\x1b\[7m\s*([0-9]+)\x1b\[0m")

def row(text,name):
    matches=[line.split("|") for line in text.splitlines()
             if ANSI.sub("",line.split("|",1)[0]).strip()==name]
    require(len(matches)==1 and len(matches[0])==4,"missing/ambiguous row "+name)
    return matches[0][1:3]

def cells(text,name):
    result=[]
    for block in row(text,name):
        s=ANSI.sub("",block)
        require(len(s)==51 and s[-1]==" ","renderer width "+name)
        result.append([s[i:i+5].strip() for i in range(0,50,5)])
    return result

def snapshot(text):
    qty=render_quantities(text)
    alias=row(text,"Stack #")
    a=ACTIVE.findall(alias[0])
    require(len(a)==1 and not ACTIVE.findall(alias[1]),"active slot marker")
    slot=int(a[0])
    require(0<=slot<7 and qty[0][slot]>0,"active slot")
    state=cells(text,"State")
    require(all(set(s)<=set("WAR") for side in state for s in side),"state encoding")
    require(all(q==0 for side in qty for q in side[7:]),"unexpected extra stacks")
    require(all(q==0 for q in qty[1][1:]),"unexpected enemy stack")
    return {"qty":qty,"state":state,"active_slot":slot,
            "shots":cells(text,"Shots"),"queue":cells(text,"Queue")}

def examine(decisions,snapshots):
    require(len(decisions)==len(snapshots)>0,"snapshot count")
    shots=[]
    candidates=[]
    lost=None
    for d,s in zip(decisions,snapshots):
        slot=s["active_slot"]
        own,enemy=s["qty"]
        kind=d["action_types"][str(d["chosen"])]
        if own[0]==0 and lost is None:lost=d["step"]
        if kind==4:
            require(slot==0,"unexpected shooter")
            shots.append(d["step"])
        attacks=[a for a in d["legal_ids"] if d["action_types"][str(a)]==3]
        if slot>=2 and own[slot]==1 and own[1]>1 and "A" in s["state"][0][1] and enemy[0]>0 and "R" in s["state"][1][0] and attacks:
            candidates.append({"step":d["step"],"state_sha256":d["sha256"],"active_slot":slot,
                "enemy_quantity":enemy[0],"main_quantity":own[1],"main_queue":s["queue"][0][1],
                "enemy_queue":s["queue"][1][0],"legal_melee_actions":attacks,"chosen":d["chosen"],
                "wait_available":any(d["action_types"][str(a)]==0 for a in d["legal_ids"])})
    return {"shooter_actions":len(shots),"shoot_steps":shots,
            "first_observed_shooter_absent_step":lost,
            "shooter_quantity_before_last_decision":snapshots[-1]["qty"][0][0],
            "retaliation_opportunity_count":len(candidates),"retaliation_opportunities":candidates}
