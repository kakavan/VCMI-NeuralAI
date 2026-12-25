#!/usr/bin/env python3
import hashlib
from pathlib import Path
import sys
def transform(s):
    def once(old,new):
        nonlocal s
        if s.count(old)!=1:raise ValueError('worker anchor')
        s=s.replace(old,new,1)
    once('    out=a.out;out.mkdir(exist_ok=False)', '''    out=a.out;out.mkdir(exist_ok=False)
    os.environ.pop("CASTLE_RESEED_REQUEST",None)
    reseed_value=os.environ.get("CASTLE_RESEED")
    reseed_turn=os.environ.get("CASTLE_RESEED_TURN")
    require((reseed_value is None)==(reseed_turn is None),"reseed environment pair")
    root_request=None
    if reseed_value is not None:
        require(reseed_value.isdecimal() and reseed_turn.isdecimal(),"reseed numeric request")
        require(str(int(reseed_value))==reseed_value and str(int(reseed_turn))==reseed_turn,"canonical request")
        require(0<int(reseed_value)<2147483647 and a.reference is not None and a.turn==int(reseed_turn),"root identity")
        root_request=out.resolve()/"native-reseed-request.txt"
        os.environ["CASTLE_RESEED_REQUEST"]=str(root_request)''')
    once('                obs=env.filter_obs(env.connector.step(action))','''                if root_request is not None and row["turn"]==int(reseed_turn):
                    tmp=root_request.with_suffix(".tmp")
                    with tmp.open("x") as f:
                        f.write(f"{reseed_value} {reseed_turn} {side}\\n")
                        f.flush();os.fsync(f.fileno())
                    require(not root_request.exists() and not root_request.with_suffix(".txt.consumed").exists(),"duplicate request")
                    os.replace(tmp,root_request)
                obs=env.filter_obs(env.connector.step(action))''')
    return s
def code():
    p=Path(__file__).resolve().parents[1]/'035-castle/castle_dual011.py';raw=p.read_bytes()
    if hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()!='448f9671a80ff94581ac25dc74941b04e3c53163':raise ValueError('worker pin')
    return p,compile(transform(raw.decode()),str(p),'exec')
if __name__=='__main__':
    p,c=code()
    sys.path.insert(0,str(p.parent))
    exec(c,{'__name__':'__main__','__file__':str(p)})
