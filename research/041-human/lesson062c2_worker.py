#!/usr/bin/env python3
"""LESSON062C2: protected early WAIT and late raid alternatives."""
import argparse
from copy import deepcopy
from pathlib import Path
import snapshot001 as S
import snapshot001_worker as W
import native_branch003 as N
import ranged002_worker as R2
from ranged005_worker import adapt
from ranged005_pair import memory,force
from ranged002_state import category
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
        cat=category(n)
        need(facts['actor'].split(':')[1]=='6' and row['round']==1 and ((cat=='wait' and n['action']['type']==0) or (cat in ('raid','secondary') and n['action']['type']==3)),'protected first-round archangel root')
        need(aid in row['legal_ids'] and a['actor']==n['actor'] and a['type'] in (0,1,2,3),'legal return alternative')
        need(n['plan_event'] is None and not n['plan_override'] and all(x is None for x in n['plan_before'].values()) and all(x is None for x in n['plan_after'].values()),'no coordination plan')
        actual=n
        if aid!=n['chosen']:
            u=restore_state(self.restored)
            # Explicit return/raid memory transport already used in RANGED005.
            # Do not keep the pending or withdrawal intent of the rejected move.
            pair,forced=force(u.p,n['memory_before'],n,row,hist,z,t,facts,R2.geometry(graph),aid)
            u.p=pair;u.plans=deepcopy(n['plan_after'])
            need(forced['chosen']==aid and forced['action']==a and memory(u.p)==forced['memory'],'forced return action')
            self.study.core=u
            actual=dict(n,**forced)
            actual.update(policy=n['policy'],policies=n['policies'],reason=forced['reason'],
                          natural_action=n['chosen'],natural_reason=n['reason'],
                          plan_before=n['plan_before'],plan_after=n['plan_after'],memory_before=n['memory_before'])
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
        root=notes[0];actor=root['actor']
        def hp(n):
            return next((v['hp'] for v in n['stacks'] if v['id']==actor),0)
        later=next((i for i,n in enumerate(notes[1:],1) if n['actor']==actor),None)
        next_self=None if later is None else dict(step=notes[later]['step'],round=notes[later]['round'],
            action=notes[later]['action'],hp=hp(notes[later]),enemy_actions=sum(n['side']!=root['side'] for n in notes[1:later]))
        # Actual first-round shooter raid and following activation, not an
        # assumed successful double-turn. Count intervening slower opponents.
        speed=(5,6,9,6,7,9,18)
        raid=next((i for i,n in enumerate(notes) if n['actor']==actor and n['round']==1 and n['action']['type']==3
                   and n['action']['target'] is not None and n['action']['target'].split(':')[1] in ('1','4')),None)
        cycle=None
        if raid is not None:
            follow=next((i for i,n in enumerate(notes[raid+1:],raid+1) if n['actor']==actor),None)
            cycle=dict(raid_step=notes[raid]['step'],raid_action=notes[raid]['action'],raid_hp=hp(notes[raid]),next_activation=None)
            if follow is not None:
                between=notes[raid+1:follow]
                enemy=[n for n in between if n['side']!=root['side']]
                cycle['next_activation']=dict(step=notes[follow]['step'],round=notes[follow]['round'],
                    action=notes[follow]['action'],hp=hp(notes[follow]),enemy_actions=len(enemy),
                    slower_enemy_actions=sum(speed[int(n['actor'].split(':')[1])]<speed[6] for n in enemy))
        r.update(attacker=j['attacker'],defender=j['defender'],baseline=j['baseline'],cycle_observation=cycle,
                 return_observation=dict(actor=actor,root_round=root['round'],root_hp=hp(root),
                    next_self=next_self,observed_hp_after_root=hp(notes[1]) if len(notes)>1 else None),
                 intervention=b.intervened,package_sha256=j['package_sha256'],state_sha256=j['state_sha256'],
                 actual_kind=notes[0]['action']['type'],
                 audit_sha256=sha(a.out/'tactic-audit.jsonl'),intervention_sha256=sha(a.out/'intervention.json'))
        atomic(path,encoded(r))
    except BaseException as e:r.update(status='FAILED',error=repr(e));atomic(path,encoded(r));raise
if __name__=='__main__':main()
