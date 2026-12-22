"""NIGHT031B: canonical IsShotBy edge ordering, with immutable raw evidence."""
import gzip
import hashlib
import json
import os
from pathlib import Path
from night031_edge_audit import REL, canonical

SCHEME="is-shot-by-aligned-record-order-v1"
RAW="observations-raw.jsonl.gz"
NORMAL="observations.jsonl.gz"
INDEX="frame-hashes.jsonl"

def require(ok,msg):
    if not ok:raise ValueError(msg)

def digest(raw):
    return hashlib.sha256(raw).hexdigest()

def normalize(raw):
    obs=json.loads(raw)
    if REL in obs["edges"]:
        rel=obs["edges"][REL]
        src,dst=rel["index"]
        attrs=rel["attrs"]
        require(len(src)==len(dst)==len(attrs),"IsShotBy edge shape")
        require(all(type(u) is int and 0<=u<len(obs["nodes"]["Unit"]) for u in src),"IsShotBy source")
        require(all(type(v) is int and 0<=v<len(obs["nodes"]["Action"]) for v in dst),"IsShotBy destination")
        records=sorted(zip(src,dst,attrs),key=lambda r:(r[0],r[1],canonical(r[2])))
        rel["index"]=[[r[i] for r in records] for i in (0,1)]
        rel["attrs"]=[r[2] for r in records]
    return canonical(obs).encode()

class Frames:
    def __init__(self,path):
        self.path=Path(path)
        self.raw=gzip.open(self.path/RAW,"xb",compresslevel=3)
        self.normal=gzip.open(self.path/NORMAL,"xb",compresslevel=3)
        self.index=(self.path/INDEX).open("x",encoding="utf-8")
        self.n=0
    def capture(self,raw):
        norm=normalize(raw)
        self.raw.write(raw+b"\n")
        self.normal.write(norm+b"\n")
        self.index.write(canonical({"schema":SCHEME,"frame":self.n,"raw_sha256":digest(raw),"sha256":digest(norm)})+"\n")
        self.n+=1
        return norm
    def close(self):
        for f in (self.raw,self.normal,self.index):f.close()
        for name in (RAW,NORMAL,INDEX):
            with (self.path/name).open("rb") as f:os.fsync(f.fileno())

def verify_stream(path,diag=None):
    rows=[json.loads(l) for l in (path/"trace.jsonl").read_text().splitlines()]
    expected=[rows[1]["sha256"]]+[r["sha256"] for r in rows if r["event"]=="transition"]
    if diag and diag["category"]=="prefix_transition_mismatch":expected.append(diag["actual"]["sha256"])
    changed=0
    with gzip.open(path/RAW,"rb") as a,gzip.open(path/NORMAL,"rb") as b,(path/INDEX).open() as c:
        for i,h in enumerate(expected):
            x,y,z=a.readline(),b.readline(),c.readline()
            require(x.endswith(b"\n") and y.endswith(b"\n") and z.endswith("\n"),"truncated canonical evidence")
            x,y=x[:-1],y[:-1]
            require(json.loads(z)=={"schema":SCHEME,"frame":i,"raw_sha256":digest(x),"sha256":h},"raw/canonical index")
            require(normalize(x)==y and digest(y)==h,"raw/canonical mismatch")
            changed+=int(x!=y)
        require(not a.read(1) and not b.read(1) and not c.read(1),"extra canonical evidence")
    return {"frames":len(expected),"reordered_frames":changed}

def stable(rows):
    out=[dict(r) for r in rows]
    if out[-1]["event"]=="result":
        for k in ("wall_seconds","exit_strategy"):out[-1].pop(k,None)
    return canonical(out)

def normalized_archive_trace(path):
    """Call only after ordinary archive validation, rehash every original frame."""
    rows=[json.loads(l) for l in (path/"trace.jsonl").read_text().splitlines()]
    require(rows[-1]["event"]=="result","archive incomplete")
    n=rows[-1]["steps"]
    expected=[rows[1]["sha256"]]+[rows[3+2*i]["sha256"] for i in range(n)]
    hashes=[]
    with gzip.open(path/NORMAL,"rb") as f:
        for h in expected:
            line=f.readline()
            require(line.endswith(b"\n") and digest(line[:-1])==h,"archive frame hash")
            hashes.append(digest(normalize(line[:-1])))
        require(not f.read(1),"archive extra frame")
    rows[1]["sha256"]=hashes[0]
    for i in range(n):
        rows[2+2*i]["sha256"]=hashes[i]
        rows[3+2*i]["sha256"]=hashes[i+1]
    rows[-1]["initial_sha256"]=hashes[0]
    rows[-1]["final_sha256"]=hashes[-1]
    return rows
