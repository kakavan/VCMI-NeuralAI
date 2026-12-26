#!/usr/bin/env python3
"""Replay from the approved early snapshot; capture intermediate logical roots."""
import argparse,inspect,json
from pathlib import Path
import snapshot001_worker as W
import native_branch003 as N
import ranged001_worker as RW
import ranged002_worker as R2
import reseed_r1c as R
from ranged004_pair import Pair
from ranged005_pair import memory,restore_pair,select,menu,force
from ranged003_study import legal_rows,opportunity
from import_human041 import atomic,encoded,digest,need
from prepare_roots_r1b import load,sha

class Replay:
    def __init__(self,a,j):
        self.a=a;self.j=j;self.p=Pair(j['attacker'],j['defender'])
        self.old=Path(j['source_lane']);self.oldz=load(self.old/'result.json')
        need(sha(self.old/'result.json')==j['source_result_sha256'],'source result hash')
        self.notes=R2.lines(self.old/'tactic-audit.jsonl')
        self.records=R2.lines(self.old/'cold-decisions.jsonl')
        need(sha(self.old/'tactic-audit.jsonl')==self.oldz['audit_sha256'] and
             digest(encoded(self.records))==self.oldz['decision_sha256'],'source traces')
        need(len(self.notes)==len(self.records)==self.oldz['executed'],'source coverage')
        self.roots={r['step']:r for r in select(self.notes)}
        self.capture=[];self.window=[];self.natural_windows={};self.forced=False
        self.root=load(Path(j['capture'])/'capture.json') if j['mode']=='branch' else None
        if self.root:
            need(sha(Path(j['capture'])/'capture.json')==j['capture_sha256'],'capture hash')
            need(self.root['step'] in self.roots and self.root['root']==self.roots[self.root['step']],'branch root identity')
    def choose(self,P,row,hist,z,t,facts,graph,index,payload,text,serial,slot):
        step=index+1;pre=memory(self.p);d=R2.geometry(graph)
        base=int(P.greedy(row,hist,z,t))
        def annotate(n):
            meta={v['id']:dict(zip(facts['stack_columns'],v['stats'])) for v in facts['stacks']}
            for v in n['stacks']:v.update(speed=meta[v['id']]['Speed'],queue=meta[v['id']]['Queue'],state=meta[v['id']]['State'])
            n.update(step=step,serial=serial,request_sha256=digest(payload))
            return n
        n=annotate(self.p.choose(row,hist,z,t,facts,d,base))
        rootstep=self.root['step'] if self.root else None
        if rootstep is None or step<=rootstep:
            need(index<len(self.notes) and n==self.notes[index],'source note parity step '+str(step))
            need(all(n[k]==self.records[index][k] for k in ('step','side','serial','chosen','actor','round','values','request_sha256','action')),'source decision parity')
        if (self.root is None and step in self.roots) or step==rootstep:
            r=self.roots[step];rows=legal_rows(row,facts,z)
            # Verify memory transport by actual reevaluation of the natural action.
            reconstructed=restore_pair(self.p.names,pre)
            check=annotate(reconstructed.choose(row,hist,z,t,facts,d,base))
            need(check==n and memory(reconstructed)==memory(self.p),'two-sided memory re-evaluation')
            self.p=reconstructed
            choices=menu(r,n,row,facts,z,t)
            evidence=dict(step=step,root=r,request_sha256=digest(payload),legal_sha256=digest(encoded(rows)),
                memory_before=pre,memory_after=memory(self.p),natural=n,choices=choices,history_count=len(hist))
            if self.root is None:
                folder=self.a.out/'captures'/f'step-{step:03d}';folder.mkdir(parents=True)
                atomic(folder/'root-request.json',payload);atomic(folder/'root-render.txt',text.encode())
                atomic(folder/'legal-menu.json',encoded(rows))
                atomic(folder/'capture.json',encoded(evidence))
                self.capture.append(dict(path=str(folder),capture_sha256=sha(folder/'capture.json'),**r,choices=choices))
            else:
                folder=Path(self.j['capture'])
                need(evidence==self.root and sha(folder/'root-request.json')==digest(payload) and
                     sha(folder/'legal-menu.json')==evidence['legal_sha256'] and
                     (folder/'root-render.txt').read_text()==text,'captured observation parity')
                aid=self.j['intervention']
                need(aid in {c['action'] for c in choices},'intervention not predeclared')
                self.p,n=force(self.p,pre,n,row,hist,z,t,facts,d,aid);n=annotate(n)
                self.forced=True
                atomic(self.a.out/'intervention.json',encoded(dict(root=evidence,actual=n)))
        if rootstep is None:
            active=[(k,r) for k,r in self.roots.items() if k<step<=k+8]
        else:
            active=[(rootstep,self.root['root'])] if rootstep<step<=rootstep+8 else []
        if active:
            rows=legal_rows(row,facts,z)
            for k,r in active:
                o=opportunity(rows,n,r['target'])
                o.update(step=step,chosen=n['chosen'],action=n['action'])
                if rootstep is None:self.natural_windows.setdefault(k,[]).append(o)
                else:self.window.append(o)
        return n

def adapt(replay):
    original=W.adapted_cold
    source=inspect.getsource(R.controller)
    anchor="""            if index==start:
                aid=a.action
                (slot/'root-request.json').write_bytes(payload)
                (slot/'root-render.txt').write_text(text)
            else:aid=C.choose(original,row,hist,P.forecasts(x,model),P.tactics(graph,row))"""
    replacement="""            z=P.forecasts(x,model);t=P.tactics(graph,row)
            note=REPLAY.choose(P,row,hist,z,t,facts,graph,index,payload,text,n,slot);aid=note['chosen']
            if index==start:
                need(aid==a.action,'initial action parity')
                (slot/'root-request.json').write_bytes(payload)
                (slot/'root-render.txt').write_text(text)
            with (slot/'tactic-audit.jsonl').open('ab') as af:af.write(encoded(note)+b'\\n')"""
    source=R2.once(source,anchor,replacement)
    def factory():
        fn=original();ns=dict(R.__dict__,REPLAY=replay)
        exec(compile(source,str(R.__file__)+'::ranged005','exec'),ns)
        fn.__globals__['controller']=ns['controller'];return fn
    return factory

def main():
    p=argparse.ArgumentParser()
    for k in ('runtime','weights','out','job'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args();W.clean();W.inputs(a);j=load(a.job)
    replay=Replay(a,j);W.adapted_cold=adapt(replay);N.execute(a,j)
    path=a.out/'result.json';z=load(path)
    try:
        notes=R2.lines(a.out/'tactic-audit.jsonl');records=R2.lines(a.out/'cold-decisions.jsonl')
        need(len(notes)==len(records)==z['executed'],'trace coverage')
        for n,r in zip(notes,records):
            need(all(n[k]==r[k] for k in ('step','side','serial','chosen','actor','round','values','request_sha256','action')),'actual trace')
        need(z['pre_action_rng']==replay.oldz['pre_action_rng'],'initial RNG parity')
        if j['mode']=='capture':
            need(notes==replay.notes and records==replay.records,'full original replay parity')
            need(all(z[k]==replay.oldz[k] for k in ('executed','decision_sha256','native_sha256','terminal','root_post','pre_action_rng')),'full original native parity')
            need(len(replay.capture)==len(replay.roots),'capture coverage')
            for c in replay.capture:
                window=replay.natural_windows.get(c['step'],[])
                path0=Path(c['path'])/'opportunities.json'
                atomic(path0,encoded(dict(window=window)))
                c['opportunities_sha256']=sha(path0)
        else:
            need(replay.forced and notes[replay.root['step']-1]['chosen']==j['intervention'],'forced action coverage')
            need(records[:replay.root['step']-1]==replay.records[:replay.root['step']-1],'exact replayed prefix')
            atomic(a.out/'opportunities.json',encoded(dict(window=replay.window)))
            z['opportunities_sha256']=sha(a.out/'opportunities.json')
        q=load(Path(j['package'])/'roots/root-0/root-request.json')
        per={str(s):RW.metrics(z,notes,q,s) for s in (0,1)}
        z.update(mode=j['mode'],source_lane=j['source_lane'],attacker=j['attacker'],defender=j['defender'],
                 metrics=per,captures=replay.capture,intervention=j.get('intervention'),
                 intervention_step=replay.root['step'] if replay.root else None,
                 audit_sha256=sha(a.out/'tactic-audit.jsonl'))
        atomic(path,encoded(z))
    except BaseException as e:z.update(status='FAILED',error=repr(e));atomic(path,encoded(z));raise
if __name__=='__main__':main()
