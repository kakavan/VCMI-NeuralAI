"""NIGHT032: fixed creature-only scenario families and observable movement telemetry."""
import copy
from fractions import Fraction
import gzip
import hashlib
import json
from pathlib import Path
import re
import zipfile
from lesson_maps029 import BASE_SHA, digest, require, render_quantities
from night_policy029 import WIDTH, model_choice
from tactical_policy028 import edges, features

SEED_START=3200001
MODES=("movement","mirror","support","initiative","shoot")
WEIGHTS=dict(zip(MODES,(5,5,4,3,3)))
CAP=64
RULES={
    "movement":"mixed identical armies; at least two legal MOVE actions",
    "mirror":"identical multi-stack armies, all legal alternatives",
    "support":"slow group vs faster troops, both composition orientations; MOVE roots",
    "initiative":"mixed fast/slow armies; WAIT and MOVE legal",
    "shoot":"identical shooter and guard armies; legal SHOOT and alternative",
}
ROWS=("Qty","Attack","Defense","Shots","Dmg (min)","Dmg (max)","HP","HP left","Speed","Queue","State")

def scenario(mode,seed):
    require(mode in MODES and type(seed) is int and seed>=SEED_START,"scenario")
    j=seed-SEED_START
    v=(j//2)%4
    n=18+j%23
    k=8+(j//23)%13
    slow=("pikeman","swordsman","halberdier","gnollMarauder")[v]
    fast=("airElemental","harpy","obsidianGargoyle","airElemental")[v]
    shooter=("marksman","woodElf","gog","magog")[v]
    def army(*pairs):
        require(2<=len(pairs)<=7 and all(q>=2 for _,q in pairs),"army size")
        return [{"type":"core:"+c,"amount":q} for c,q in pairs]+[{} for _ in range(7-len(pairs))]
    if mode=="mirror":
        red=army((slow,n),(slow,n+3),(slow,n+6))
        blue=copy.deepcopy(red)
    elif mode=="movement":
        red=army((slow,n),(fast,k),(slow,n+4))
        blue=copy.deepcopy(red)
    elif mode=="shoot":
        red=army((shooter,n),(slow,n+5),(fast,k))
        blue=copy.deepcopy(red)
    elif mode=="support":
        red=army((slow,n),(slow,n+4),(slow,n+8))
        blue=army((fast,k+3),(fast,k+4),(fast,k+5))
    else:
        red=army((fast,k+2),(fast,k+5),(slow,n))
        blue=army((slow,n),(slow,n+3),(fast,k))
    if mode in ("support","initiative") and j%2:red,blue=blue,red
    return {"mode":mode,"family_id":f"{mode}-{v}","variant":v,"split":"validation" if v==3 else "development","seed":seed,"mirror":red==blue,"armies":{"red":red,"blue":blue}}

def patch_objects(original,sc):
    out=copy.deepcopy(original)
    heroes={k:v for k,v in original.items() if v.get("type")=="hero"}
    require(set(heroes)=={"hero_0","hero_1","hero_2","hero_3"},"template hero identities")
    for name,obj in heroes.items():
        opt=obj["options"]
        owner="red" if name in ("hero_0","hero_2") else "blue"
        require(opt["owner"]==owner and opt["type"]=="ml:"+name and len(opt["army"])==7,"template hero options")
        require(set(("experience","primarySkills","secondarySkills","spellBook"))<=set(opt),"template skills")
        dst=out[name]["options"]
        dst.update(army=copy.deepcopy(sc["armies"][owner]),experience=0,
                   primarySkills={"attack":0,"defense":0,"knowledge":1,"spellpower":1},
                   secondarySkills=[],spellBook=["preset"])
    check=copy.deepcopy(out)
    for name in heroes:
        for field in ("army","experience","primarySkills","secondarySkills","spellBook"):
            check[name]["options"][field]=heroes[name]["options"][field]
    require(check==original,"unexpected object change")
    return out

def make_map(src,dst,sc):
    require(digest(src)==BASE_SHA and not dst.exists(),"map provenance")
    with zipfile.ZipFile(src) as z:
        require(z.testzip() is None and set(z.namelist())=={"header.json","objects.json","surface_terrain.json"} and len(z.namelist())==3,"template members")
        entries=[(copy.copy(i),z.read(i)) for i in z.infolist()]
    new=patch_objects(json.loads(dict((i.filename,v) for i,v in entries)["objects.json"]),sc)
    with zipfile.ZipFile(dst,"x") as w:
        for i,v in entries:
            w.writestr(i,json.dumps(new,sort_keys=True,ensure_ascii=False).encode() if i.filename=="objects.json" else v)
    with zipfile.ZipFile(dst) as w:
        require(w.testzip() is None and json.loads(w.read("objects.json"))==new,"map readback")
        require(all(w.read(i.filename)==v for i,v in entries if i.filename!="objects.json"),"non-object member changed")
    require(digest(src)==BASE_SHA,"source changed")
    return digest(dst)

def cells(text,name):
    text=re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]","",text)
    rows=[line.split("|") for line in text.splitlines() if line.split("|",1)[0].strip()==name]
    require(len(rows)==1 and len(rows[0])==4,"missing or ambiguous render row "+name)
    out=[]
    for block in rows[0][1:3]:
        require(len(block)==51 and block[-1]==" ","render width "+name)
        values=[block[i:i+5].strip() for i in range(0,50,5)]
        out.append([int(x) if re.fullmatch(r"-?\d+",x) else x for x in values])
    return out

def capture(path,env,step,state_hash):
    text=env.render()
    row={"step":step,"state_sha256":state_hash,"slots":{name:cells(text,name) for name in ROWS}}
    require(render_quantities(text)==[[int(x or 0) for x in side] for side in row["slots"]["Qty"]],"quantity decoder")
    with (path/"movement-observations.jsonl").open("a") as f:
        f.write(json.dumps(row,sort_keys=True,allow_nan=False)+"\n")

def audit_movement(path,sc):
    trace=[json.loads(x) for x in (path/"trace.jsonl").read_text().splitlines()]
    decisions=trace[2:-1:2]
    rows=[json.loads(x) for x in (path/"movement-observations.jsonl").read_text().splitlines()]
    require(len(rows)==len(decisions) and bool(rows),"movement coverage")
    for row,dec in zip(rows,decisions):
        require(row["step"]==dec["step"] and row["state_sha256"]==dec["sha256"] and set(row["slots"])==set(ROWS),"movement state join")
        for side in range(2):
            for slot in range(10):
                q=row["slots"]["Qty"][side][slot]
                if q!="":
                    require(type(q) is int and q>0,"live quantity")
                    for name in ("Attack","Defense","Dmg (min)","Dmg (max)","HP","HP left","Speed"):
                        require(type(row["slots"][name][side][slot]) is int,"live attribute "+name)
    first=rows[0]["slots"]
    expected=[[x.get("amount",0) for x in sc["armies"][s]]+[0,0,0] for s in ("red","blue")]
    require([[int(x or 0) for x in side] for side in first["Qty"]]==expected,"runtime initial army quantities")
    if sc["mirror"]:
        for name in ("Qty","Attack","Defense","Shots","Dmg (min)","Dmg (max)","HP","HP left","Speed"):
            require(first[name][0]==first[name][1],"mirror runtime stats differ: "+name)
        values={v["BATTLE_SIDE"]:v["ARMY_VALUE_NOW_REL0"] for v in trace[1]["players"]}
        require(set(values)=={0,1} and values[0]==values[1]>0,"mirror initial army value")
    return {"rows":len(rows),"sha256":digest(path/"movement-observations.jsonl"),"initial_speeds":first["Speed"],"mirror_stats_checked":sc["mirror"]}

def allowed_modes(cov):
    low=min(Fraction(cov[m]["batches"],WEIGHTS[m]) for m in MODES)
    return tuple(m for m in MODES if Fraction(cov[m]["batches"],WEIGHTS[m])==low)

def choose_mode(cov,proposal):
    allowed=allowed_modes(cov)
    return proposal if proposal in allowed else allowed[0]

def history(base):
    cov={m:{"batches":0,"roots":0,"actions":0,"battles":0,"excluded":0,"quarantined":0,"types":[0]*5} for m in MODES}
    seen=set()
    for path in sorted(Path(base).glob("*/batch-*/report.json")):
        r=json.loads(path.read_text())
        require(r["experiment"]=="NIGHT032","foreign history")
        f=r["facts"]
        if f["status"]!="PASS":continue
        d=cov[f["mode"]]
        d["batches"]+=1
        for k,src in (("roots","complete_roots"),("actions","labeled_actions"),("battles","battles"),("excluded","excluded"),("quarantined","quarantined_roots")):d[k]+=f[src]
        for t in range(5):d["types"][t]+=f["action_types"][str(t)]
        for lane in f["lanes"]:
            if lane.get("initial"):seen.add(lane["initial"])
    return {},cov,seen

def record_outcomes(cov,facts):
    out=cov.setdefault("outcomes",{"roots":0,"exploratory_gain_sum_pp":0.0})
    for root in facts.get("tempo",{}).get("roots",[]):
        out["roots"]+=1
        out["exploratory_gain_sum_pp"]+=root["gain_enemy_pp"]

def select_root(rows,mode,seed,refpath):
    candidates=[]
    for d in rows[2:-1:2]:
        types=list(d["action_types"].values())
        if not 2<=len(types)<=CAP:continue
        if mode in ("movement","support") and types.count(2)<2:continue
        if mode=="initiative" and not (0 in types and 2 in types):continue
        if mode=="shoot" and not (4 in types and len(set(types))>1):continue
        if mode=="mirror" and len(set(types))<2:continue
        candidates.append(d)
    if not candidates:return None
    early=[x for x in candidates if x["step"]<=8]
    pool=early or candidates
    return pool[seed%len(pool)]

def root_evidence(path,d,graph):
    rows=[json.loads(x) for x in (path/"movement-observations.jsonl").read_text().splitlines()]
    row=rows[d["step"]-1]
    require(row["state_sha256"]==d["sha256"],"root telemetry hash")
    ids=d["legal_ids"]
    kinds={int(k):v for k,v in d["action_types"].items()}
    actions={a:{"type":kinds[a]} for a in ids}
    for key in (("Action","By","Unit"),("Action","EndsAt","Hex"),
                ("Unit","BecomesMeleeThreatAfter","Action"),("Unit","BecomesShootThreatAfter","Action"),
                ("Unit","BecomesMeleeTargetAfter","Action"),("Unit","BecomesShootTargetAfter","Action")):
        name=":".join(key)
        present=key in graph["edges"] or str(key) in graph["edges"]
        for a in ids:actions[a][name]=[] if present else None
        if not present:continue
        for src,dst,attrs in edges(graph,key):
            a=src if key[0]=="Action" else dst
            if a in actions:actions[a][name].append({"index":dst if key[0]=="Action" else src,"attrs":attrs})
    for a,v in features(graph,ids,kinds).items():actions[a]["estimated_exchange"]=v
    return {"schema":1,"state_sha256":d["sha256"],"step":d["step"],"slot_stats":row["slots"],"actions":actions,"notes":"Engine graph relations are conditional estimates, not guaranteed follow-up attacks. Slot telemetry is not a graph-node identity mapping."}
