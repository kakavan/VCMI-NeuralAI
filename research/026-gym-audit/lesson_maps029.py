"""T01 map construction: only army fields change in the pinned two-player template."""
import copy
import hashlib
import json
from pathlib import Path
import re
import zipfile

BASE_SHA="a12f0e0d1a4ac51c587b7ffd5d62a837e396e680a0adadcc27f9a04ec05a92f8"
SPLITS=(0,1,3,5)
POLICIES=("attack_first","retaliation_aware")
SEED=275001
ENEMY=50

def require(ok,msg):
    if not ok: raise ValueError(msg)
def digest(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def armies(n,enemy=ENEMY):
    require(type(enemy) is int and enemy in (25,50),"invalid enemy count")
    require(type(n) is int and n in SPLITS,"invalid split")
    red=[{"amount":40,"type":"core:marksman"},{"amount":60-n,"type":"core:pikeman"}]+[{"amount":1,"type":"core:pikeman"} for _ in range(n)]
    blue=[{"amount":enemy,"type":"core:swordsman"}]
    return {"red":red+[{} for _ in range(7-len(red))],"blue":blue+[{} for _ in range(7-len(blue))]}

def patch_objects(original,n,enemy=ENEMY):
    require(type(original) is dict,"unexpected objects format")
    out=copy.deepcopy(original)
    expected=armies(n,enemy)
    heroes={k:v for k,v in original.items() if v.get("type")=="hero"}
    require(set(heroes)=={"hero_0","hero_1","hero_2","hero_3"},"unexpected heroes")
    for name in sorted(heroes):
        opt=heroes[name]["options"]
        owner=opt["owner"]
        require(owner==("red" if name in ("hero_0","hero_2") else "blue"),"owner mismatch")
        require(opt["type"]=="ml:"+name and isinstance(opt["army"],list) and len(opt["army"])==7,"hero identity/army schema")
        out[name]["options"]["army"]=copy.deepcopy(expected[owner])
    check=copy.deepcopy(out)
    for name in heroes:
        check[name]["options"]["army"]=heroes[name]["options"]["army"]
    require(check==original,"non-army change")
    return out

def make_map(src,dst,n,enemy=ENEMY):
    require(digest(src)==BASE_SHA,"base map SHA")
    require(not dst.exists(),"destination exists")
    with zipfile.ZipFile(src) as z:
        names=z.namelist()
        require(len(names)==len(set(names)) and set(names)=={"header.json","objects.json","surface_terrain.json"} and z.testzip() is None,"unexpected map members")
        header=json.loads(z.read("header.json"))
        require(set(header["players"])=={"red","blue"},"unexpected players")
        obj=json.loads(z.read("objects.json"))
        new=patch_objects(obj,n,enemy)
        # ZipFile.writestr mutates ZipInfo (CRC, sizes, header_offset).
        # Never pass metadata belonging to the source reader to the writer.
        entries=[(copy.copy(info),z.read(info)) for info in z.infolist()]
        payload={info.filename:raw for info,raw in entries}
        with zipfile.ZipFile(dst,"x") as w:
            for info,raw in entries:
                w.writestr(info,json.dumps(new,ensure_ascii=False,indent=2).encode() if info.filename=="objects.json" else raw)
    # Reopen both independently; verify unchanged source and exact other members.
    with zipfile.ZipFile(dst) as w, zipfile.ZipFile(src) as z:
        require(w.testzip() is None and z.testzip() is None and w.namelist()==names,"map integrity")
        require(all(z.read(k)==payload[k] for k in names),"source member changed")
        require(all(w.read(k)==payload[k] for k in names if k!="objects.json"),"non-object bytes changed")
        require(json.loads(w.read("objects.json"))==new,"map readback")
    require(digest(src)==BASE_SHA,"base map changed")
    return {"split":n,"sha256":digest(dst),"armies":armies(n,enemy)}

def private_map_dir(slot):
    # cp -a preserves symlinks. Never write through a copied Maps/gym link
    # to the original repository. Only replace links inside the private slot.
    slot=Path(slot)
    require(slot.is_dir() and not slot.is_symlink(),"private slot is not a real directory")
    cur=slot
    for part in ("Maps","gym"):
        cur=cur/part
        if cur.is_symlink():
            cur.unlink()
        cur.mkdir(exist_ok=True)
        require(cur.is_dir() and not cur.is_symlink() and cur.resolve().is_relative_to(slot.resolve()),"unsafe private map path")
    return cur

def expected_quantities(n,enemy=ENEMY):
    a=armies(n,enemy)
    return [[x.get("amount",0) for x in a[side]]+[0,0,0] for side in ("red","blue")]

def render_quantities(text):
    # Pinned render_v15.cpp: 16-char header, 2-char dividers,
    # 10 five-character stack columns per side, empty slot blank.
    text=re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]","",text)
    rows=[line.split("|") for line in text.splitlines() if line.split("|",1)[0].strip()=="Qty"]
    require(len(rows)==1 and len(rows[0])==4,"quantity row missing/ambiguous")
    result=[]
    for block in rows[0][1:3]:
        # Divider PadLeft("|",2) contributes one trailing space.
        require(len(block)==51 and block[-1]==" ","quantity column width")
        vals=[block[i:i+5].strip() for i in range(0,50,5)]
        require(all(not v or v.isdigit() for v in vals),"invalid quantity")
        result.append([int(v or 0) for v in vals])
    return result
