"""One model process per native battle; deterministic single-thread inference."""
import hashlib
import json
from pathlib import Path
import sys
import torch
from bridge_g001b import MODEL_SHA,digest,require
from model_g001 import load,tensorize,best

def setup(path):
    require(digest(path)==MODEL_SHA,"checkpoint hash")
    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    torch.use_deterministic_algorithms(True)
    return load(path)

def choose(model,g):
    ids=g["active_action_ids"]
    require(bool(ids) and len(ids)==len(set(ids)),"legal set")
    x=tensorize(g,model.ns,model.es)
    with torch.no_grad():pred=model(x)
    return ids[best(pred,x[2])]

def main():
    m=setup(Path(sys.argv[1]))
    print("G001_READY",flush=True)
    for line in sys.stdin.buffer:
        require(line.endswith(b"\n"),"truncated request")
        raw=line[:-1]
        print(json.dumps({"action":choose(m,json.loads(raw)),"sha256":hashlib.sha256(raw).hexdigest()}),flush=True)
if __name__=="__main__":main()
