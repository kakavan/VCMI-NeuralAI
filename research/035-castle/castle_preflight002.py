"""Verify the exact G002 RPC against both perspectives of the accepted control."""
import gzip
import hashlib
import json
import os
from pathlib import Path
import subprocess
from castle_bridge002 import MODEL_SHA,validate_prediction,digest,require

SOURCE="CASTLE-002-20261222T175008Z-2868896"
REPORT_SHA="e30c50c449db07f123cce0b1bd420deef14e19deac7aa461dc0fdc8e5d671b9e"

def preflight(root,learning,model):
    source=root/"data/factions/castle/compatibility"/SOURCE
    report=source/"report.json"
    require(digest(report)==REPORT_SHA,"preflight source report hash")
    r=json.loads(report.read_text())
    require(r["rows"][0]["status"]=="PASS" and r["rows"][0]["decisions"]==[40,34],"preflight control identity")
    battle=source/"battle-01/battle"
    rows=[json.loads(line) for line in (battle/"decisions.jsonl").read_text().splitlines()]
    require(len(rows)==74 and [x["turn"] for x in rows]==list(range(1,75)),"preflight turns")
    require([sum(x["side"]==s for x in rows) for s in (0,1)]==[40,34],"preflight sides")
    graphs=[]
    for row in rows:
        with gzip.open(battle/f"graph-{row['turn']:04d}.json.gz","rb") as f:raw=f.read()
        require(hashlib.sha256(raw).hexdigest()==row["graph_sha256"] and b"\n" not in raw,"preflight graph hash")
        require(json.loads(raw)["active_action_ids"]==row["legal_ids"],"preflight legal list")
        graphs.append(raw)
    require(digest(model)==MODEL_SHA,"preflight checkpoint")
    here=Path(__file__).resolve().parent
    env=os.environ.copy()
    env.update(PYTHONPATH=str(here)+":"+str(here.parent/"026-gym-audit"),PYTHONNOUSERSITE="1",
               OMP_NUM_THREADS="1",MKL_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1")
    proc=subprocess.run([str(learning),"-u",str(here/"castle_infer002.py"),str(model)],
                        input=b"".join(raw+b"\n" for raw in graphs),capture_output=True,env=env,timeout=180)
    if proc.returncode!=0:
        raise RuntimeError("neural preflight failed: "+proc.stderr.decode(errors="replace")[-12000:])
    lines=proc.stdout.splitlines()
    require(len(lines)==75 and lines[0]==b"G002_CASTLE_READY","preflight response coverage")
    for raw,row,line in zip(graphs,rows,lines[1:]):
        validate_prediction(raw,row["legal_ids"],json.loads(line))
    require(digest(model)==MODEL_SHA,"preflight checkpoint changed")
    return {"source":SOURCE,"source_report_sha256":REPORT_SHA,"graphs":74,"by_side":[40,34],
            "model_sha256":MODEL_SHA,"learning_python":str(learning),"new_battles":0}
