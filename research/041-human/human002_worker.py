#!/usr/bin/env python3
"""Replay HUMAN001 in R1C dual native runtime; archive both active-side legal menus."""
import argparse,inspect,json,hashlib
from pathlib import Path
import snapshot001_worker as W
from human002_source import Source
from ranged003_study import legal_rows
from import_human041 import atomic,encoded,digest,need
from prepare_roots_r1b import load,sha
WARM_BLOB='c0e3607355467c7be06d6c103a1e2d89bbab6c47'

def once(s,a,b):
    need(s.count(a)==1,'warm replay source anchor '+a[:90])
    return s.replace(a,b,1)

class Replay:
    def __init__(self,a,j):
        self.a=a;self.j=j;self.src=Source(Path(j['archive']));self.count=0
    def choose(self,P,raw,payload,q,text,row,facts,hist,x,model,i,n):
        need(i==self.count+1,'replay step continuity')
        out=self.a.out
        try:
            aid=self.src.check(i,raw,payload,q,facts,n)
            self.count=i
            if self.j['mode']=='discover':
                z=P.forecasts(x,model);t=P.tactics(json.loads(P.normalize(json.dumps(q['graph'],allow_nan=False).encode())),row)
                base=int(P.greedy(row,hist,z,t));need(base in row['legal_ids'],'model baseline legal')
                rows=legal_rows(row,facts,z)
                need(len(t)==len(rows),'tactical row coverage')
                for k,v in enumerate(rows):v['tactical']=[float(w) for w in t[k]]
                folder=out/'captures'/f'step-{i:03d}';folder.mkdir(parents=True)
                atomic(folder/'root-request.json',payload);atomic(folder/'root-render.txt',text.encode())
                atomic(folder/'legal-menu.json',encoded(rows))
                atomic(folder/'capture.json',encoded(dict(step=i,side=row['side'],serial=n,actor=facts['actor'],round=row['round'],
                    recorded=aid,greedy005=base,action=facts['actions'][str(aid)],stacks=facts['stacks'],stack_columns=facts['stack_columns'],
                    request_sha256=digest(payload),legal_sha256=sha(folder/'legal-menu.json'),
                    features_shape=list(x.shape),features_dtype=str(x.dtype),features_sha256=digest(x.tobytes()),history_count=len(hist))))
            return aid
        except BaseException as e:
            folder=out/'captures'/'mismatch';folder.mkdir(parents=True,exist_ok=True)
            atomic(folder/'root-request.json',payload);atomic(folder/'root-render.txt',text.encode())
            atomic(folder/'prefix-actions.txt',raw)
            atomic(folder/'capture.json',encoded(dict(step=i,error=repr(e),matched=self.count)))
            if i in self.src.ai_by_step:
                atomic(folder/'expected-request.json',self.src.files[f'bridge/request-{n}.json'])
            raise

def run(a,j):
    p=Path(W.__file__);raw=p.read_bytes()
    need(hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()==WARM_BLOB,'warm code pin')
    replay=Replay(a,j);s=inspect.getsource(W.warm)
    s=once(s,"    elif j['mode']=='replay':\n        need(ref is not None,'benchmark replay needs reference')",
        "    elif j['mode']=='discover':\n        need(ref is None,'discovery without reference')\n    elif j['mode']=='replay':\n        need(ref is not None,'benchmark replay needs reference')")
    s=once(s,"            aid=int(P.greedy(row,hist,P.forecasts(x,model),P.tactics(graph,row)))\n            i=len(sent)+1",
        "            i=len(sent)+1\n            aid=REPLAY.choose(P,raw,payload,q,text,row,facts,hist,x,model,i,n)")
    s=once(s,"        elif j['mode']=='replay':\n            old=Path(j['reference'])",
        "        elif j['mode']=='discover':\n            need(not snap.exists(),'unexpected discovery snapshot')\n        elif j['mode']=='replay':\n            old=Path(j['reference'])")
    ns=dict(W.__dict__,REPLAY=replay)
    exec(compile(s,str(p)+'::human002','exec'),ns)
    ns['warm'](a,j)
    path=a.out/'result.json';z=load(path)
    try:
        replay.src.finish(a.out,z);need(replay.count==92,'complete semantic replay')
        if j['mode']=='discover':
            rows=load(a.out/'decisions.json')
            for r in rows:
                cap=load(a.out/'captures'/f"step-{r['step']:03d}"/'capture.json')
                need(cap['recorded']==r['chosen'] and cap['action']==r['action'] and cap['request_sha256']==r['request_sha256'],'capture/actual trace linkage')
        z.update(source_sha256=replay.src.plan()['archive_sha256'],source_native_sha256=digest(encoded(replay.src.native)),
            source_verified=True,human_actions=48,ai_actions=44,training_labels=0)
        atomic(path,encoded(z))
    except BaseException as e:z.update(status='FAILED',error=repr(e));atomic(path,encoded(z));raise

def main():
    p=argparse.ArgumentParser()
    for k in ('runtime','weights','out','job'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args();W.clean();W.inputs(a);run(a,load(a.job))
if __name__=='__main__':main()
