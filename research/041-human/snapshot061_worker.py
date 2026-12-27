#!/usr/bin/env python3
"""Unseeded exact warm discovery/capture/graph and autonomous cold suffix."""
import argparse,hashlib,inspect,json
from pathlib import Path
import snapshot001_worker as W
import snapshot001 as S
from sfguard002_worker import Study
from ranged005_worker import adapt
from ranged002_worker import lines
from snapshot061_state import pack_state,restore_state
from import_human041 import atomic,encoded,digest,need
from prepare_roots_r1b import load,sha
WARM_BLOB='c0e3607355467c7be06d6c103a1e2d89bbab6c47'
def once(s,a,b):
    need(s.count(a)==1,'warm source anchor '+a[:90])
    return s.replace(a,b,1)
class Recorder:
    def __init__(self,a,j,restored=None):
        self.a=a;self.j=j;self.study=Study(j,capture=False)
        self.expected=lines(Path(j['reference'])/'tactic-audit.jsonl') if j.get('reference') else None
        self.restored=restored
        if restored is not None:self.study.core=restore_state(restored)
    def choose(self,P,row,hist,z,t,facts,graph,index,payload,text,serial,slot):
        if self.restored is not None and index+1==self.restored['step']:
            v=self.restored
            need(digest(payload)==v['request_sha256'] and digest(encoded(graph))==v['graph_sha256'] and
                len(hist)==v['history_count'] and row['side']==v['side'] and facts['actor']==v['actor'] and
                row['round']==v['round'] and serial==v['serial'],'restored input identity')
        n=self.study.choose(P,row,hist,z,t,facts,graph,index,payload,text,serial,slot)
        n.update(graph_sha256=digest(encoded(graph)),history_count=len(hist))
        if self.expected is not None:
            need(index<len(self.expected) and n==self.expected[index],'autonomous note parity step '+str(index+1))
        if self.restored is not None and index+1==self.restored['step']:
            need(digest(encoded(n))==self.restored['reference_note_sha256'],'restored root note')
            need(n['memory_before']==self.restored['tactic_memory'] and n['plan_before']==self.restored['plan_memory'],'restored before memories')
        return n
    def warm(self,P,row,hist,x,model,facts,graph,i,payload,text,n):
        z=P.forecasts(x,model);t=P.tactics(graph,row)
        note=self.choose(P,row,hist,z,t,facts,graph,i-1,payload,text,n,self.a.out)
        with (self.a.out/'tactic-audit.jsonl').open('ab') as af:af.write(encoded(note)+b'\n')
        return note['chosen']
def run_warm(a,j):
    raw=Path(W.__file__).read_bytes()
    need(hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()==WARM_BLOB,'warm code pin')
    rec=Recorder(a,j);s=inspect.getsource(W.warm)
    s=once(s,"    elif j['mode']=='replay':\n        need(ref is not None,'benchmark replay needs reference')",
        "    elif j['mode']=='discover':\n        need(ref is None,'discovery without reference')\n    elif j['mode']=='replay':\n        need(ref is not None,'benchmark replay needs reference')")
    s=once(s,"            aid=int(P.greedy(row,hist,P.forecasts(x,model),P.tactics(graph,row)))\n            i=len(sent)+1",
        "            i=len(sent)+1\n            aid=REC.warm(P,row,hist,x,model,facts,graph,i,payload,text,n)")
    s=once(s,"        elif j['mode']=='replay':\n            old=Path(j['reference'])",
        "        elif j['mode']=='discover':\n            need(not snap.exists(),'unexpected discovery snapshot')\n        elif j['mode']=='replay':\n            old=Path(j['reference'])")
    ns=dict(W.__dict__,REC=rec)
    exec(compile(s,str(W.__file__)+'::snapshot061','exec'),ns)
    ns['warm'](a,j)
    p=a.out/'result.json';z=load(p)
    try:
        notes=lines(a.out/'tactic-audit.jsonl');records=load(a.out/'decisions.json')
        need(len(notes)==len(records)==z['decisions'],'warm trace coverage')
        if rec.expected is not None:
            need(notes==rec.expected,'full two-sided note parity')
            old=load(Path(j['reference'])/'result.json')
            need(all(z[k]==old[k] for k in ('decision_sha256','native_sha256','terminal','decisions')),'warm full native parity')
        for i,(n,r) in enumerate(zip(notes,records)):
            need(n['history_count']==i and all(n[k]==r[k] for k in ('step','side','serial','chosen','actor','round','values','request_sha256','action')),'warm note link')
            if i:need(n['memory_before']==notes[i-1]['memory'] and n['plan_before']==notes[i-1]['plan_after'],'warm memory chain')
        z.update(attacker=j['attacker'],defender=j['defender'],enabled=j['enabled'],
            audit_sha256=sha(a.out/'tactic-audit.jsonl'))
        atomic(p,encoded(z))
    except BaseException as e:z.update(status='FAILED',error=repr(e));atomic(p,encoded(z));raise
def run_cold(a,j):
    pkg=Path(j['package']);ref=Path(j['reference'])
    inventory=S.package_inventory(pkg)
    need(digest(encoded(inventory))==j['package_sha256'],'sealed package')
    v=load(pkg/'policy-state.json');m=load(pkg/'roots/root-0/manifest.json')
    need(sha(pkg/'policy-state.json')==j['state_sha256'],'sealed policy state')
    need(v['names']==[j['attacker'],j['defender']] and v['enabled']==j['enabled'],'policy identity')
    need(v['step']==m['step']==j['step'] and v['request_sha256']==m['root_request_sha256'],'state/native identity')
    need(j['seed']==0,'parity must be unseeded')
    rec=Recorder(a,j,v);W.adapted_cold=adapt(rec)
    W.cold(a,j)
    p=a.out/'result.json';z=load(p)
    try:
        expected=rec.expected[v['step']-1:];notes=lines(a.out/'tactic-audit.jsonl');records=lines(a.out/'cold-decisions.jsonl')
        need(notes==expected and len(notes)==len(records)==z['executed'],'full autonomous suffix notes')
        need(z['seed']==0 and z['bootstrap_actions']==0 and z['prefix_omitted']==v['step']-1,'cold-only parity')
        need(z['pre_action_rng']==m['files']['randomizer.bin']['sha256'],'unmodified RNG')
        need(S.package_inventory(pkg)==inventory,'package immutable')
        for n,r in zip(notes,records):
            need(all(n[k]==r[k] for k in ('step','side','serial','chosen','actor','round','values','request_sha256','action')),'cold note link')
        z.update(attacker=j['attacker'],defender=j['defender'],enabled=j['enabled'],
            policy_state_sha256=j['state_sha256'],package_sha256=j['package_sha256'],
            audit_sha256=sha(a.out/'tactic-audit.jsonl'),full_tactic_plan_parity=True)
        atomic(p,encoded(z))
    except BaseException as e:z.update(status='FAILED',error=repr(e));atomic(p,encoded(z));raise
def main():
    p=argparse.ArgumentParser()
    for k in ('runtime','weights','out','job'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args();W.clean();W.inputs(a);j=load(a.job)
    if j['mode']=='cold':run_cold(a,j)
    else:run_warm(a,j)
if __name__=='__main__':main()
