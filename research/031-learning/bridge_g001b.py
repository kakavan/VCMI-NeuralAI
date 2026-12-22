"""Engine-side RPC to the separate, already validated learning venv."""
import hashlib
import json
from pathlib import Path
import subprocess

MODEL_SHA="049d52617e0bf1c60c8f5c2af372eb717fb209402b850b58e4846f35c529a024"

def require(ok,msg):
    if not ok:raise RuntimeError(msg)

def digest(path):
    with Path(path).open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()

class Bridge:
    def __init__(self,python,model):
        require(digest(model)==MODEL_SHA,"checkpoint hash")
        service=Path(__file__).resolve().parent/"infer_g001b.py"
        self.proc=subprocess.Popen([str(python),"-u",str(service),str(model)],stdin=subprocess.PIPE,stdout=subprocess.PIPE)
        try:
            require(self.proc.stdout.readline()==b"G001_READY\n","inference startup")
        except BaseException:
            self.proc.kill();self.proc.wait()
            raise
    def choose(self,payload,ids):
        require(b"\n" not in payload,"invalid graph line")
        self.proc.stdin.write(payload+b"\n");self.proc.stdin.flush()
        result=json.loads(self.proc.stdout.readline())
        action=result["action"]
        require(type(action) is int and action in ids and result["sha256"]==hashlib.sha256(payload).hexdigest(),"inference response")
        return action
    def close(self):
        self.proc.stdin.close()
        try:
            require(self.proc.wait(timeout=10)==0,"inference exit")
        finally:
            if self.proc.poll() is None:self.proc.kill();self.proc.wait()
            self.proc.stdout.close()
