"""CASTLE 0.1 fixed mirror armies and evidence validation."""
import hashlib
import json
from pathlib import Path
from night032 import make_map, cells, ROWS
from lesson_maps029 import require
HERE=Path(__file__).resolve().parent
KNOWLEDGE=json.loads((HERE/"castle-knowledge.json").read_text())
QUANTITIES=(100,70,50,30,20,10,5)
POLICIES=("attack_first","retaliation_aware")

def scenario():
    army=[{"type":"core:"+x["upgrade"],"amount":q} for x,q in zip(KNOWLEDGE["levels"],QUANTITIES)]
    require(len(army)==7 and sum(x["amount"] for x in army)==285,"castle army")
    return {"faction":"castle","mirror":True,"armies":{"red":army,"blue":[dict(x) for x in army]}}

def validate_initial(row):
    slots=row["slots"]
    require([[int(x or 0) for x in s] for s in slots["Qty"]]==[list(QUANTITIES)+[0,0,0]]*2,"initial quantities")
    for k in ("Attack","Defense","Shots","Dmg (min)","Dmg (max)","HP","HP left","Speed"):
        require(slots[k][0]==slots[k][1],"initial mirror stats: "+k)
        require(all(type(x) is int for x in slots[k][0][:7]),"missing numeric stat "+k)
    require(row["values"][0]==row["values"][1]>0,"initial relative value")
    return {KNOWLEDGE["levels"][i]["upgrade"]:{k:slots[k][0][i] for k in ("Attack","Defense","Shots","Dmg (min)","Dmg (max)","HP","Speed")} for i in range(7)}

def validate_records(rows,ends):
    require(len(ends)==2 and set(ends)=={0,1},"both sides must finish")
    require(rows and [r["turn"] for r in rows]==list(range(1,len(rows)+1)),"turn sequence")
    validate_initial(rows[0])
    counts=[0,0]
    for r in rows:
        s=r["side"]
        require(s in (0,1) and r["local_step"]==counts[s]+1,"side sequence")
        counts[s]+=1
        require(r["legal_ids"] and len(r["legal_ids"])==len(set(r["legal_ids"])) and r["chosen"] in r["legal_ids"],"legality")
        require(set(r["action_types"])=={str(a) for a in r["legal_ids"]} and set(r["action_types"].values())<=set(range(5)),"action schema")
    require(min(counts)>0,"no decisions for one side")
    for s in (0,1):
        require(ends[s]["steps"]==counts[s] and ends[s]["terminal"] and not ends[s]["truncated"],"terminal coverage")
    require(ends[0]["winner"]==ends[1]["winner"] and ends[0]["winner"] in (0,1),"winner disagreement")
    require(ends[0]["values"]==ends[1]["values"],"terminal values disagree")
    return {"decisions":counts,"winner":ends[0]["winner"],"initial_values":rows[0]["values"],"final_values":ends[0]["values"],
            "loss_pct":[100*(a-b)/a for a,b in zip(rows[0]["values"],ends[0]["values"])],
            "initial_stats":validate_initial(rows[0])}
