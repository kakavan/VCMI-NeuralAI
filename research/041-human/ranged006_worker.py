#!/usr/bin/env python3
"""Three independently enabled first-round interventions, both policies stateful."""
import argparse
from pathlib import Path
import snapshot001_worker as W
import native_branch003 as N
import ranged001_worker as RW
import ranged002_worker as R2
from ranged005_worker import adapt
from ranged005_pair import memory,force
from ranged004_pair import Pair
from ranged003_study import legal_rows,opportunity
from ranged006_policy import FACTORS,BITS,CONTEXTS,event,candidate
from import_human041 import atomic,encoded,digest,need
from prepare_roots_r1b import load,sha

class Experiment:
    def __init__(self,a,j):
        self.a=a;self.j=j;self.context=(j['attacker'],j['defender'],j['focal_side'])
        need(self.context in CONTEXTS and type(j['mask']) is int and 0<=j['mask']<8,'factor schedule')
        self.p=Pair(*self.context[:2]);self.events={};self.windows={}
    def choose(self,P,row,hist,z,t,facts,graph,index,payload,text,serial,slot):
        step=index+1;pre=memory(self.p);d=R2.geometry(graph)
        base=int(P.greedy(row,hist,z,t))
        def annotate(n):
            meta={v['id']:dict(zip(facts['stack_columns'],v['stats'])) for v in facts['stacks']}
            for v in n['stacks']:v.update(speed=meta[v['id']]['Speed'],queue=meta[v['id']]['Queue'],state=meta[v['id']]['State'])
            n.update(step=step,serial=serial,request_sha256=digest(payload))
            return n
        natural=annotate(self.p.choose(row,hist,z,t,facts,d,base))
        n=natural;f=event(natural,self.context[2])
        rows=None
        if f is not None and f not in self.events:
            aid=candidate(f,self.context,natural,row,facts,z,t)
            enabled=bool(self.j['mask']&BITS[f])
            status='disabled' if not enabled else 'unavailable' if aid is None else 'already_natural' if aid==natural['chosen'] else 'applied'
            if status=='applied':
                need(step>1,'initial action must not change')
                self.p,n=force(self.p,pre,natural,row,hist,z,t,facts,d,aid)
                n=annotate(n)
            rows=legal_rows(row,facts,z)
            folder=self.a.out/'captures'/f;folder.mkdir(parents=True)
            atomic(folder/'root-request.json',payload);atomic(folder/'root-render.txt',text.encode())
            atomic(folder/'legal-menu.json',encoded(rows))
            ev=dict(factor=f,step=step,side=row['side'],actor=n['actor'],enabled=enabled,status=status,
                candidate=aid,natural=natural,actual=n,memory_before=pre,memory_after=memory(self.p),
                request_sha256=digest(payload),legal_sha256=digest(encoded(rows)),history_count=len(hist))
            atomic(folder/'capture.json',encoded(ev));self.events[f]=ev;self.windows[f]=[]
        active=[(k,v) for k,v in self.events.items() if v['step']<step<=v['step']+8]
        if active:
            if rows is None:rows=legal_rows(row,facts,z)
            for k,v in active:
                actual_target=v['actual']['action']['target'];natural_target=v['natural']['action']['target']
                o=opportunity(rows,n,actual_target)
                o.update(step=step,chosen=n['chosen'],action=n['action'],actual_target=actual_target,
                    natural_target=natural_target,natural_target_attack_count=sum(x['type'] in (3,4) and x['target']==natural_target for x in rows))
                self.windows[k].append(o)
        return n

def main():
    p=argparse.ArgumentParser()
    for k in ('runtime','weights','out','job'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args();W.clean();W.inputs(a);j=load(a.job)
    exp=Experiment(a,j);W.adapted_cold=adapt(exp);N.execute(a,j)
    path=a.out/'result.json';z=load(path)
    try:
        notes=R2.lines(a.out/'tactic-audit.jsonl');records=R2.lines(a.out/'cold-decisions.jsonl')
        need(len(notes)==len(records)==z['executed'],'trace coverage')
        fside=j['focal_side'];applied={}
        for f,v in exp.events.items():
            n=v['actual'];old=v['natural'];step=v['step']
            need(notes[step-1]==n and step>1 and n['side']==fside,'factor actual note')
            need(v['memory_before']==notes[step-2]['memory'] and v['memory_after']==n['memory'],'factor memory linkage')
            if v['status']=='applied':
                need(v['enabled'] and n['chosen']==v['candidate'] and n['chosen']!=old['chosen'],'applied factor')
                applied[step]=f
            else:need(n==old,'unapplied factor changed action')
        for n,r in zip(notes,records):
            need(all(n[k]==r[k] for k in ('step','side','serial','chosen','actor','round','values','request_sha256','action')),'actual trace')
            need(n['reason'].startswith('forced_')==(n['step'] in applied),'unexpected intervention')
        status={}
        for f in FACTORS:
            if f not in exp.events:
                status[f]=dict(enabled=bool(j['mask']&BITS[f]),status='not_observed' if j['mask']&BITS[f] else 'disabled',step=None,candidate=None)
                continue
            v=exp.events[f];folder=a.out/'captures'/f
            atomic(folder/'opportunities.json',encoded(dict(window=exp.windows[f])))
            status[f]=dict(enabled=v['enabled'],status=v['status'],step=v['step'],candidate=v['candidate'],
                natural_action=v['natural']['chosen'],actual_action=v['actual']['chosen'],
                natural_semantics=v['natural']['action'],actual_semantics=v['actual']['action'],
                capture_sha256=sha(folder/'capture.json'),opportunities_sha256=sha(folder/'opportunities.json'))
        atomic(a.out/'factor-events.json',encoded(status))
        q=load(Path(j['package'])/'roots/root-0/root-request.json')
        per={str(s):RW.metrics(z,notes,q,s) for s in (0,1)}
        need(abs(per['0']['own_loss']-z['own_loss'])<1e-12 and abs(per['0']['enemy_loss']-z['enemy_loss'])<1e-12,'outcome orientation')
        z.update(attacker=j['attacker'],defender=j['defender'],focal_side=fside,mask=j['mask'],
                 metrics=per,factors=status,applied_count=len(applied),factor_sha256=sha(a.out/'factor-events.json'),
                 audit_sha256=sha(a.out/'tactic-audit.jsonl'))
        atomic(path,encoded(z))
    except BaseException as e:z.update(status='FAILED',error=repr(e));atomic(path,encoded(z));raise
if __name__=='__main__':main()
