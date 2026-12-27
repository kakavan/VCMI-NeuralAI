#!/usr/bin/env python3
"""SAFE-SHOT002: reply to observed enemy marksman fire on friendly shooters."""
import argparse
from copy import deepcopy
from pathlib import Path
import snapshot001_worker as W
import native_branch003 as N
import ranged002_worker as R2
from sfguard002_worker import Study
from ranged005_worker import adapt
from ranged005_pair import memory
from snapshot061_state import pack_state,restore_state
from import_human041 import atomic,encoded,digest,need
from prepare_roots_r1b import load,sha
SAME=('executed','decision_sha256','native_sha256','terminal','root_post','pre_action_rng')
def shot_choice(row,facts,n):
    if row['side']!=1 or row['round']!=1 or facts['actor']!='1:1' or n['action']['type']!=4 or n['action']['target']!='0:4':
        return None
    if n['plan_event'] is not None or n['plan_override']:return None
    s={v['id']:v for v in n['stacks']}
    if any(k not in s or (s[k]['shots'] or 0)<=0 for k in ('0:1','0:4')):return None
    ids=[aid for aid in row['legal_ids'] if facts['actions'][str(aid)]==dict(n['action'],target='0:1')]
    return min(ids) if ids else None

def shooter_pressure(action):
    return action is not None and action['actor']=='0:1' and action['type']==4 and action['target'] in ('1:1','1:4')

class Trial(Study):
    def __init__(self,j):
        super().__init__(j,capture=False);self.roots=[];self.actual=None;self.iv=None;self.first_marksman_shot=False;self.enemy_first_shot=None;self.pressure_gate=None
        self.reference=Path(j['reference']) if j.get('reference') else None
        self.expected=None
        if self.reference:
            need(sha(self.reference/'result.json')==j['reference_sha256'],'reference result')
            old=load(self.reference/'result.json')
            need(sha(self.reference/'tactic-audit.jsonl')==old['audit_sha256'],'reference trace')
            self.expected=R2.lines(self.reference/'tactic-audit.jsonl')
    def choose(self,P,row,hist,z,t,facts,graph,index,payload,text,serial,slot):
        n=super().choose(P,row,hist,z,t,facts,graph,index,payload,text,serial,slot)
        step=index+1
        if self.expected is not None and (self.iv is None or step<=self.iv['step']):
            need(index<len(self.expected) and n==self.expected[index],'source note parity step '+str(step))
        if row['round']==1 and n['actor']=='0:1' and n['action']['type']==4 and self.enemy_first_shot is None:
            self.enemy_first_shot=deepcopy(n['action'])
        if row['side']==1 and row['round']==1 and facts['actor']=='1:1' and n['action']['type']==4 and not self.first_marksman_shot:
            self.first_marksman_shot=True
            self.pressure_gate=dict(step=step,enemy_first_shot=deepcopy(self.enemy_first_shot),pressure=shooter_pressure(self.enemy_first_shot))
            aid=shot_choice(row,facts,n) if self.j['candidate'] and self.pressure_gate['pressure'] else None
            if aid is not None:
                self.iv=dict(step=step,actor=n['actor'],request_sha256=digest(payload),baseline=n['chosen'],
                             action=aid,semantics=facts['actions'][str(aid)])
        if self.iv is not None and step==self.iv['step']:
            aid=self.iv['action'];s=row['side']
            need(s==1 and row['round']==1 and facts['actor']==self.iv['actor'] and digest(payload)==self.iv['request_sha256'],'root identity')
            need(n['chosen']==self.iv['baseline'] and n['action']['type']==4 and aid in row['legal_ids'],'root choice')
            a=facts['actions'][str(aid)]
            need(a==self.iv['semantics'] and a['type']==4 and a['actor']==n['actor'] and a['end_hexes']==n['action']['end_hexes'],'same shooter and position')
            need(n['plan_event'] is None and not n['plan_override'],'protected shooter')
            v=pack_state([self.j['attacker'],self.j['defender']],self.j['enabled'],
                         dict(n,history_count=len(hist),graph_sha256=digest(encoded(graph))))
            u=restore_state(v);i=row['legal_ids'].index(aid);d=R2.geometry(graph)
            small=dict(row,legal_ids=[aid],action_types={str(aid):4})
            chosen=u.p.sides[s].choose(small,hist,z[i:i+1],t[i:i+1],dict(facts,actions={str(aid):a}),d,aid)
            seen=u.p.sides[1-s].choose(row,hist,z,t,facts,d,aid)
            need(chosen['chosen']==seen['chosen']==aid and chosen['action']==a,'actual shooter memory')
            u.plans=deepcopy(n['plan_after']);state=memory(u.p)
            need(state[str(s)]==n['memory'][str(s)],'shooter memory differs')
            self.core=u
            actual=dict(n,chosen=aid,action=a,reason='forced_shooter_target',override=aid!=n['baseline'],
                        observer_reason=seen['reason'],memory=state)
            self.actual=dict(step=step,baseline=n,actual=actual,legal_ids=row['legal_ids'],state=v)
            atomic(slot/'intervention.json',encoded(self.actual));return actual
        if self.iv is None and row['side']==1 and row['round']==1 and n['action']['type']==4 and n['actor'].split(':')[1] in ('1','4') and n['actor'] not in {r['actor'] for r in self.roots}:
            menu=[dict(action=aid,semantics=facts['actions'][str(aid)]) for aid in sorted(row['legal_ids']) if facts['actions'][str(aid)]['type']==4 and facts['actions'][str(aid)]['end_hexes']==n['action']['end_hexes']]
            need(any(x['action']==n['chosen'] for x in menu),'baseline missing')
            root=dict(step=step,actor=n['actor'],request_sha256=digest(payload),baseline=n['chosen'],
                      baseline_semantics=n['action'],menu=menu,round=row['round'])
            self.roots.append(root)
            folder=slot/'captures'/f'step-{step:03d}';folder.mkdir(parents=True)
            atomic(folder/'root-request.json',payload);atomic(folder/'root-render.txt',text.encode())
            atomic(folder/'root-options.json',encoded(root))
        return n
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
        if t.reference:
            old=load(t.reference/'result.json')
            need(r['pre_action_rng']==old['pre_action_rng'],'source RNG')
            if t.iv is None:
                need(notes==t.expected and all(r[k]==old[k] for k in SAME),'control parity')
            else:
                need(t.actual is not None and notes[t.iv['step']-1]['chosen']==t.iv['action'] and notes[:t.iv['step']-1]==t.expected[:t.iv['step']-1],'exact prefix/intervention')
        if t.pressure_gate is not None:
            pg=t.pressure_gate
            prior=[n['action'] for n in notes[:pg['step']-1] if n['round']==1 and n['actor']=='0:1' and n['action']['type']==4]
            need(pg['enemy_first_shot']==(prior[0] if prior else None) and pg['pressure']==shooter_pressure(prior[0] if prior else None),'observed pressure history')
            need(t.iv is None or pg['pressure'],'pressure gate')
        if t.iv is None:atomic(a.out/'root-options.json',encoded(t.roots))
        q=load(Path(j['package'])/'roots/root-0/root-request.json')
        r.update(attacker=j['attacker'],defender=j['defender'],enabled=j['enabled'],phase=j['phase'],
                 metrics={str(s):R2.RW.metrics(r,notes,q,s) for s in (0,1)},
                 audit_sha256=sha(a.out/'tactic-audit.jsonl'),intervention=t.iv,candidate=j['candidate'],pressure_gate=t.pressure_gate,
                 evidence_sha256=sha(a.out/('intervention.json' if t.iv else 'root-options.json')))
        atomic(path,encoded(r))
    except BaseException as e:r.update(status='FAILED',error=repr(e));atomic(path,encoded(r));raise
if __name__=='__main__':main()
