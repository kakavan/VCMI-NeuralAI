#!/usr/bin/env python3
"""SNAPSHOT061B: protected shooter nonattack intervention on sealed root."""
import argparse
from copy import deepcopy
from pathlib import Path
import snapshot001 as S
import snapshot001_worker as W
import native_branch003 as N
import ranged002_worker as R2
from ranged005_worker import adapt
from ranged005_pair import memory
from snapshot061_state import restore_state
from snapshot061_worker import Recorder
from import_human041 import atomic,encoded,digest,need
from prepare_roots_r1b import load,sha

class Branch(Recorder):
    def __init__(self,a,j,v):
        # Do not expose the original continuation to the seeded policy.
        super().__init__(a,{k:w for k,w in j.items() if k!='reference'},v)
        self.job=j;self.intervened=False
    def choose(self,P,row,hist,z,t,facts,graph,index,payload,text,serial,slot):
        n=super().choose(P,row,hist,z,t,facts,graph,index,payload,text,serial,slot)
        if index+1!=self.restored['step']:return n
        aid=self.job['action'];s=row['side'];a=facts['actions'][str(aid)]
        need(n['action']['type']==4 and facts['actor'].split(':')[1] in ('1','4'),'protected shooter root')
        need(aid in row['legal_ids'] and a['actor']==n['actor'] and (aid==n['chosen'] or a['type'] in (0,1,2)),'legal nonattack or original shot')
        need(n['plan_event'] is None and not n['plan_override'],'protected root policy')
        actual=n
        if aid!=n['chosen']:
            u=restore_state(self.restored)
            i=row['legal_ids'].index(aid);d=R2.geometry(graph)
            small=dict(row,legal_ids=[aid],action_types={str(aid):a['type']})
            fs=dict(facts,actions={str(aid):a})
            chosen=u.p.sides[s].choose(small,hist,z[i:i+1],t[i:i+1],fs,d,aid)
            seen=u.p.sides[1-s].choose(row,hist,z,t,facts,d,aid)
            need(chosen['chosen']==seen['chosen']==aid and chosen['action']==a,'actual shooter action observed')
            # Shooter actions do not start a coordination plan. Preserve the
            # original plan expiry, but never the rejected observer's memory.
            u.plans=deepcopy(n['plan_after'])
            state=memory(u.p)
            # WAIT/DEFEND/MOVE may legitimately change acting-side memory.
            # Never keep the memory of the rejected shot.
            self.study.core=u
            actual=dict(n,chosen=aid,action=a,reason='forced_nonattack',
                        override=aid!=n['baseline'],observer_reason=seen['reason'],memory=state)
            self.intervened=True
        atomic(slot/'intervention.json',encoded(dict(step=index+1,baseline=n,actual=actual,
            target_changed=self.intervened,legal_ids=row['legal_ids'],action_semantics=a,
            request_sha256=digest(payload),history_count=len(hist))))
        return actual

def main():
    p=argparse.ArgumentParser()
    for k in ('runtime','weights','out','job'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args();W.clean();W.inputs(a);j=load(a.job)
    pkg=Path(j['package']);inv=S.package_inventory(pkg);v=load(pkg/'policy-state.json')
    need(digest(encoded(inv))==j['package_sha256'] and sha(pkg/'policy-state.json')==j['state_sha256'],'sealed policy package')
    need(v['step']==j['step'] and v['names']==[j['attacker'],j['defender']] and v['enabled']==j['enabled'],'policy identity')
    b=Branch(a,j,v);W.adapted_cold=adapt(b);N.execute(a,j)
    path=a.out/'result.json';r=load(path)
    try:
        notes=R2.lines(a.out/'tactic-audit.jsonl');records=R2.lines(a.out/'cold-decisions.jsonl')
        need(len(notes)==len(records)==r['executed'] and records[0]['chosen']==j['action'],'actual suffix')
        need(notes[0]['memory_before']==v['tactic_memory'] and notes[0]['plan_before']==v['plan_memory'],'root memory')
        for i,(n,x) in enumerate(zip(notes,records)):
            need(n['history_count']==n['step']-1 and all(n[k]==x[k] for k in ('step','side','serial','chosen','actor','round','values','request_sha256','action')),'trace join')
            if i:need(n['memory_before']==notes[i-1]['memory'] and n['plan_before']==notes[i-1]['plan_after'],'both memory chains')
        need(b.intervened==(j['action']!=j['baseline']),'intervention identity')
        need(S.package_inventory(pkg)==inv,'package changed')
        r.update(attacker=j['attacker'],defender=j['defender'],baseline=j['baseline'],
                 intervention=b.intervened,package_sha256=j['package_sha256'],state_sha256=j['state_sha256'],
                 actual_kind=notes[0]['action']['type'],
                 audit_sha256=sha(a.out/'tactic-audit.jsonl'),intervention_sha256=sha(a.out/'intervention.json'))
        atomic(path,encoded(r))
    except BaseException as e:r.update(status='FAILED',error=repr(e));atomic(path,encoded(r));raise
if __name__=='__main__':main()
