#!/usr/bin/env python3
"""SAFE-RAID001: late raid target preference, both roles, no reference actions."""
import argparse
from copy import deepcopy
from pathlib import Path
import snapshot001_worker as W
import native_branch003 as N
import ranged002_worker as R2
from sfguard002_worker import Study
from ranged005_worker import adapt
from ranged005_pair import memory,force
from lesson062c2 import select_actions
from import_human041 import atomic,encoded,digest,need
from prepare_roots_r1b import load,sha

def eligible(row,facts,n):
    s=row['side'];a=n['action']
    if row['round']!=1 or facts['actor']!=f'{s}:6' or a['type']!=3 or a['target']!=f'{1-s}:4':return False
    if n['reason']!='raid_shooter' or n['plan_event'] is not None or n['plan_override']:return False
    if any(v is not None for v in n['plan_before'].values()) or any(v is not None for v in n['plan_after'].values()):return False
    st={v['id']:v for v in n['stacks']}
    if any(k not in st or (st[k]['shots'] or 0)<=0 for k in (f'{1-s}:1',f'{1-s}:4')):return False
    pre=n['memory_before'][str(s)]
    return pre.get('waited')==row['round'] and bool(pre.get('home')) and not pre.get('pending')

class Trial(Study):
    def __init__(self,j):
        super().__init__(j,capture=False);self.iv=None
    def choose(self,P,row,hist,z,t,facts,graph,index,payload,text,serial,slot):
        n=super().choose(P,row,hist,z,t,facts,graph,index,payload,text,serial,slot)
        if not self.j['candidate'] or self.iv is not None or not self.j['enabled'][row['side']] or not eligible(row,facts,n):return n
        d=R2.geometry(graph);s=row['side'];pre=n['memory_before']
        opts=select_actions(facts,row['legal_ids'],n['chosen'],d,pre[str(s)]['home'])
        aid=next((x['action'] for x in opts if x['role']=='raid_shooter_1'),None)
        if aid is None:return n
        a=facts['actions'][str(aid)]
        need(aid in row['legal_ids'] and a['type']==3 and a['target']==f'{1-s}:1' and a['actor']==n['actor'],'legal raid target')
        pair,forced=force(self.core.p,pre,n,row,hist,z,t,facts,d,aid)
        need(forced['chosen']==aid and forced['action']==a and memory(pair)==forced['memory'],'raid memory')
        self.core.p=pair;self.core.plans=deepcopy(n['plan_after'])
        actual=dict(n,**forced)
        # Keep the pre-action observed stack metadata for downstream diagnostics.
        actual.update(stacks=n['stacks'],policy=n['policy'],policies=n['policies'],
                      natural_action=n['chosen'],natural_reason=n['reason'],
                      plan_before=n['plan_before'],plan_after=n['plan_after'],memory_before=pre)
        self.iv=dict(step=index+1,actor=n['actor'],request_sha256=digest(payload),baseline=n['chosen'],action=aid,semantics=a)
        atomic(slot/'intervention.json',encoded(dict(intervention=self.iv,baseline=n,actual=actual,
            legal_ids=row['legal_ids'],options=opts)))
        folder=slot/'captures'/'raid';folder.mkdir(parents=True)
        atomic(folder/'root-request.json',payload);atomic(folder/'root-render.txt',text.encode())
        return actual

def main():
    p=argparse.ArgumentParser()
    for k in ('runtime','weights','out','job'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args();W.clean();W.inputs(a);j=load(a.job)
    t=Trial(j);W.adapted_cold=adapt(t);N.execute(a,j)
    path=a.out/'result.json';r=load(path)
    try:
        notes=R2.lines(a.out/'tactic-audit.jsonl');records=R2.lines(a.out/'cold-decisions.jsonl')
        need(len(notes)==len(records)==r['executed'] and records[0]['chosen']==j['action'],'trace count/root')
        for i,(n,x) in enumerate(zip(notes,records)):
            need(n['step']==i+1 and all(n[k]==x[k] for k in ('step','side','serial','chosen','actor','round','values','request_sha256','action')),'trace join')
            if i:need(n['memory_before']==notes[i-1]['memory'] and n['plan_before']==notes[i-1]['plan_after'],'both memory chains')
        if t.iv is None:
            atomic(a.out/'root-options.json',encoded([]))
        else:
            iv=load(a.out/'intervention.json')
            need(iv['actual']==notes[t.iv['step']-1] and t.iv['action'] in iv['legal_ids'],'actual intervention')
        q=load(Path(j['package'])/'roots/root-0/root-request.json')
        r.update(attacker=j['attacker'],defender=j['defender'],enabled=j['enabled'],phase=j['phase'],
                 metrics={str(s):R2.RW.metrics(r,notes,q,s) for s in (0,1)},
                 audit_sha256=sha(a.out/'tactic-audit.jsonl'),intervention=t.iv,candidate=j['candidate'],
                 evidence_sha256=sha(a.out/('intervention.json' if t.iv else 'root-options.json')))
        atomic(path,encoded(r))
    except BaseException as e:r.update(status='FAILED',error=repr(e));atomic(path,encoded(r));raise
if __name__=='__main__':main()
