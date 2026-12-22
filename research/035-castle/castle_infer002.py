"""Separate learning venv; no weight updates."""
import hashlib
import json
from pathlib import Path
import sys
import torch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"031-learning"))
from model_g001 import load,tensorize
from tie_g002 import select
from canonical031 import normalize
from castle_bridge002 import MODEL_SHA,digest,require

def main():
    path=Path(sys.argv[1])
    require(digest(path)==MODEL_SHA,"checkpoint hash")
    torch.set_num_threads(1);torch.set_num_interop_threads(1)
    torch.use_deterministic_algorithms(True)
    model=load(path)
    print("G002_CASTLE_READY",flush=True)
    for line in sys.stdin.buffer:
        require(line.endswith(b"\n"),"request newline")
        raw=line[:-1]
        g=json.loads(normalize(raw))
        x=tensorize(g,model.ns,model.es)
        with torch.no_grad():pred=model(x)
        action=select(pred,x[2])
        print(json.dumps({"sha256":hashlib.sha256(raw).hexdigest(),"ids":g["active_action_ids"],"action":action,
                          "scores":pred.tolist(),"model_sha256":MODEL_SHA},allow_nan=False),flush=True)
    require(digest(path)==MODEL_SHA,"checkpoint changed")
if __name__=="__main__":main()
