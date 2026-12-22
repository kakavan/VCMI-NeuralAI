"""G002 compatibility only: strict RPC and auditable action selection."""
import hashlib
import json
from pathlib import Path
import subprocess
import numpy as np
MODEL_SHA="65d9b6cb3729e83bee83fc410fe428522267ccbcea5ccdc78c4bb681078947f4"
EPS=1e-5

def require(ok,msg):
    if not ok:raise ValueError(msg)

def digest(path):
    with Path(path).open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()

def validate_prediction(raw,ids,reply):
    require(reply["sha256"]==hashlib.sha256(raw).hexdigest(),"inference graph hash")
    require(reply["ids"]==ids and ids and len(ids)==len(set(ids)),"inference legal IDs")
    scores=np.asarray(reply["scores"],dtype=np.float32)
    require(scores.shape==(len(ids),6) and np.isfinite(scores).all(),"inference score shape")
    e=(scores[:,0]+scores[:,3])/np.float32(2)
    o=(scores[:,1]+scores[:,4])/np.float32(2)
    mask=e.max()-e<=EPS
    chosen=min(a for a,ok in zip(ids,mask & (o-o[mask].min()<=EPS)) if ok)
    require(type(reply["action"]) is int and reply["action"]==chosen,"inference selection")
    require(reply["model_sha256"]==MODEL_SHA,"inference model hash")
    return chosen

class Bridge:
    def __init__(self,python,model):
        require(digest(model)==MODEL_SHA,"G002 checkpoint")
        self.model=model
        self.proc=subprocess.Popen([str(python),"-u",str(Path(__file__).with_name("castle_infer002.py")),str(model)],stdin=subprocess.PIPE,stdout=subprocess.PIPE)
        try:
            require(self.proc.stdout.readline()==b"G002_CASTLE_READY\n","inference startup")
        except BaseException:
            self.proc.kill();self.proc.wait()
            raise

    def choose(self,raw,ids):
        require(b"\n" not in raw,"graph line")
        self.proc.stdin.write(raw+b"\n");self.proc.stdin.flush()
        reply=json.loads(self.proc.stdout.readline())
        validate_prediction(raw,ids,reply)
        return reply

    def close(self):
        try:
            self.proc.stdin.close()
            require(self.proc.wait(timeout=10)==0,"inference exit")
            require(digest(self.model)==MODEL_SHA,"checkpoint changed")
        finally:
            if self.proc.poll() is None:self.proc.kill();self.proc.wait()
            self.proc.stdout.close()
