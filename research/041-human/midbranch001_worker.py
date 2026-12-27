#!/usr/bin/env python3
"""MIDBRANCH001 worker: replay a recorded battle with the same seed, optionally
replace ONE decision, then continue with the same tactics.
Every decision before the replaced one must equal the source record exactly."""
import argparse,json
from pathlib import Path
import snapshot001_worker as W
import native_branch003 as N
import ranged002_worker as R2
from ranged005_worker import adapt
from sfguard002_worker import Study
from midbranch001_core import alternatives,forced_choose
from import_human041 import atomic,encoded,digest,need
from prepare_roots_r1b import load,sha
SAME=('executed','decision_sha256','native_sha256','terminal','root_post','pre_action_rng')

class Forced:
    def __init__(self,core,aid):self.core=core;self.aid=aid
    def choose(self,row,hist,z,t,facts,d,base):
        return forced_choose(self.core,row,hist,z,t,facts,d,base,self.aid)

class Branch(Study):
    def __init__(self,j,source_notes):
        super().__init__(j,capture=False)
        self.source=source_notes;self.mid=j['mid'];self.menu=[];self.matched=0;self.forced=False
    def choose(self,P,row,hist,z,t,facts,graph,index,payload,text,serial,slot):
        step=index+1;iv=self.mid.get('intervention')
        args=(P,row,hist,z,t,facts,graph,index,payload,text,serial,slot)
        if iv and step==iv['step']:
            need(digest(payload)==iv['request_sha256'],'intervention observation differs')
            real=self.core;self.core=Forced(real,iv['action'])
            try:n=super().choose(*args)
            finally:self.core=real
            self.forced=True
        else:n=super().choose(*args)
        if iv is None or step<iv['step']:
            need(index<len(self.source) and json.loads(encoded(n))==self.source[index],'source parity at step '+str(step))
            self.matched+=1
        side=self.mid['side']
        # Step 1 is the sealed root action and is never replaced.
        if iv is None and step>1 and row['side']==side and row['round']<=self.mid['max_round']:
            opts=alternatives(n['chosen'],row['legal_ids'],facts['actions'],z,self.mid['alternatives'])
            if opts:
                self.menu.append(dict(step=step,round=row['round'],actor=n['actor'],chosen=n['chosen'],
                    action=n['action'],request_sha256=digest(payload),
                    options=[dict(o,detail=facts['actions'][str(o['action'])]) for o in opts]))
        return n

def main():
    p=argparse.ArgumentParser()
    for k in ('runtime','weights','out','job'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args();W.clean();W.inputs(a);j=load(a.job)
    source=Path(j['mid']['source'])
    need(sha(source/'result.json')==j['mid']['source_result_sha256'],'source result hash')
    old=load(source/'result.json')
    need(sha(source/'tactic-audit.jsonl')==old['audit_sha256'],'source trace hash')
    study=Branch(j,R2.lines(source/'tactic-audit.jsonl'))
    W.adapted_cold=adapt(study);N.execute(a,j)
    path=a.out/'result.json';z=load(path)
    try:
        notes=R2.lines(a.out/'tactic-audit.jsonl');records=R2.lines(a.out/'cold-decisions.jsonl')
        need(len(notes)==len(records)==z['executed'],'trace coverage')
        for i,(n,r) in enumerate(zip(notes,records)):
            need(all(n[k]==r[k] for k in ('step','side','serial','chosen','actor','round','values','request_sha256','action')),'actual trace')
            if i:need(n['memory_before']==notes[i-1]['memory'] and n['plan_before']==notes[i-1]['plan_after'],'memory chain')
        need(z['pre_action_rng']==old['pre_action_rng'],'seeded state differs from source')
        iv=j['mid'].get('intervention')
        if iv is None:
            need(all(z[k]==old[k] for k in SAME) and study.matched==len(records),'control is not identical to source')
            atomic(a.out/'midmenu.json',encoded(study.menu))
        else:
            need(study.forced and notes[iv['step']-1]['chosen']==iv['action'] and study.matched==iv['step']-1,'intervention not executed')
        q=load(Path(j['package'])/'roots/root-0/root-request.json')
        z.update(metrics={str(s):R2.RW.metrics(z,notes,q,s) for s in (0,1)},matched_decisions=study.matched,
                 intervention=iv,audit_sha256=sha(a.out/'tactic-audit.jsonl'))
        atomic(path,encoded(z))
    except BaseException as e:z.update(status='FAILED',error=repr(e));atomic(path,encoded(z));raise
if __name__=='__main__':main()
