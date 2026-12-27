#!/usr/bin/env python3
"""Actual native battles using the anchor plus learned legal actions."""
import argparse
from copy import deepcopy
from pathlib import Path
import snapshot001_worker as W
import native_branch003 as N
import ranged002_worker as R2
from ranged005_worker import adapt
from ranged005_pair import memory,force
from ranged002_state import category
from safe_shot002_worker import Trial as Anchor
from lesson062c1 import select_actions as retreat_menu
from lesson062c2 import select_actions as raid_menu
from experience001_core import features,choose,MAX_OVERRIDES
from import_human041 import atomic,encoded,digest,need
from prepare_roots_r1b import load,sha

def menu(row,facts,n,d):
    if row['round']>=18 or n['plan_event'] is not None or n['plan_override'] or any(v is not None for v in n['plan_before'].values()) or any(v is not None for v in n['plan_after'].values()):return []
    a=n['action'];actor=facts['actor'];base=n['chosen']
    if a['type']==4 and actor.split(':')[1] in ('1','4'):
        return sorted(i for i in row['legal_ids'] if facts['actions'][str(i)]['type']==4 and facts['actions'][str(i)]['end_hexes']==a['end_hexes'])
    if actor.split(':')[1]=='6':
        cat=category(n);home=n['memory_before'][str(row['side'])].get('home')
        if not home:return []
        if row['round']==2 and cat=='return' and a['type']==2:return [x['action'] for x in retreat_menu(facts,row['legal_ids'],base,d,home)]
        if row['round']==1 and ((cat=='wait' and a['type']==0) or (cat=='raid' and a['type']==3)):
            return [x['action'] for x in raid_menu(facts,row['legal_ids'],base,d,home)]
    return []
class Trial(Anchor):
    def __init__(self,j):
        super().__init__(dict(j,candidate=j['focal']==1,capture=False))
        self.job=j;self.model=load(Path(j['model']))
        need(sha(Path(j['model']))==j['model_sha256'],'model pin')
        self.observations=[];self.changes=[];self.forced=False
    def choose(self,P,row,hist,z,t,facts,graph,index,payload,text,serial,slot):
        n=super().choose(P,row,hist,z,t,facts,graph,index,payload,text,serial,slot)
        step=index+1
        if index==0 or row['side']!=self.job['focal'] or len(self.changes)>=MAX_OVERRIDES or (self.iv is not None and self.iv['step']==step):return n
        d=R2.geometry(graph);ids=menu(row,facts,n,d)
        if len(set(ids))<2:return n
        need(n['chosen'] in ids and len(ids)==len(set(ids)),'candidate menu')
        feat=features(row,facts,z,t,n,ids)
        natural=n['chosen'];aid=choose(self.model,feat,natural)
        forced=self.job.get('forced')
        if forced and step==forced['step']:
            need(digest(payload)==forced['request_sha256'] and aid==forced['baseline'] and forced['action'] in ids,'intervention root identity')
            aid=forced['action'];self.forced=True
        if self.job['collect']:
            self.observations.append(dict(step=step,actor=n['actor'],round=n['round'],request_sha256=digest(payload),
                chosen=aid,natural=natural,features=feat,actions={str(i):facts['actions'][str(i)] for i in ids}))
        if aid==natural:return n
        pre=n['memory_before'];pair,forced_note=force(self.core.p,pre,n,row,hist,z,t,facts,d,aid)
        need(forced_note['chosen']==aid and memory(pair)==forced_note['memory'],'learned action memory')
        self.core.p=pair;self.core.plans=deepcopy(n['plan_after'])
        actual=dict(n,**forced_note)
        actual.update(stacks=n['stacks'],policy=n['policy'],policies=n['policies'],natural_action=natural,
            natural_reason=n['reason'],plan_before=n['plan_before'],plan_after=n['plan_after'],memory_before=pre)
        self.changes.append(dict(step=step,request_sha256=digest(payload),natural=natural,chosen=aid,action=actual['action']))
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
        if j.get('forced'):
            v=j['forced'];need(t.forced and notes[v['step']-1]['chosen']==v['action'],'forced root executed')
        for v in t.observations:
            n=notes[v['step']-1];need(n['chosen']==v['chosen'] and n['request_sha256']==v['request_sha256'],'observation actual')
        if t.pressure_gate is not None:
            pg=t.pressure_gate;prior=[n['action'] for n in notes[:pg['step']-1] if n['round']==1 and n['actor']=='0:1' and n['action']['type']==4]
            need(pg['enemy_first_shot']==(prior[0] if prior else None),'counterfire history')
        atomic(a.out/'learning-menu.json',encoded(t.observations));atomic(a.out/'learning-changes.json',encoded(t.changes))
        q=load(Path(j['package'])/'roots/root-0/root-request.json')
        r.update(attacker=j['attacker'],defender=j['defender'],focal=j['focal'],phase=j['phase'],
                 metrics={str(s):R2.RW.metrics(r,notes,q,s) for s in (0,1)},model_sha256=j['model_sha256'],
                 learned_changes=len(t.changes),anchor_intervention=t.iv,forced=j.get('forced'),
                 audit_sha256=sha(a.out/'tactic-audit.jsonl'),menu_sha256=sha(a.out/'learning-menu.json'),
                 changes_sha256=sha(a.out/'learning-changes.json'))
        atomic(path,encoded(r))
    except BaseException as e:r.update(status='FAILED',error=repr(e));atomic(path,encoded(r));raise
if __name__=='__main__':main()
