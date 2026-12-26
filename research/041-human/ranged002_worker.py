#!/usr/bin/env python3
"""RANGED002 source capture and stateful/frozen cold continuations."""
import argparse,hashlib,inspect,json,sys
from pathlib import Path
import snapshot001_worker as W
import native_branch003 as N
import ranged001_worker as RW
import reseed_r1c as R
from ranged001_tempo import make_strategy
from ranged002_state import dump,restore,category,menu,override
from import_human041 import atomic,encoded,digest,need
from prepare_roots_r1b import load,sha
WARM_BLOB='c0e3607355467c7be06d6c103a1e2d89bbab6c47'
def save(p,z):atomic(p,encoded(z))
def lines(p):return [json.loads(x) for x in p.read_text().splitlines()]
def once(s,a,b):
    need(s.count(a)==1,'source anchor '+a[:90]);return s.replace(a,b,1)
def geometry(graph):
    from castle_tactics007 import geometry,edges
    return geometry(tuple(sorted((a,b) for a,b,_ in edges(graph,('Hex','Adjacent','Hex')))))[1]
def note_of(P,obj,row,hist,z,t,facts,graph):
    pre=dump(obj)
    note=RW.observe(P,obj,row,hist,z,t,facts,graph)
    note.update(state_before=digest(encoded(pre)),state_after=digest(encoded(dump(obj))),
                canonical_sha256=digest(P.normalize(json.dumps(graph,allow_nan=False).encode())))
    return note,pre
def source(a,j):
    p=Path(W.__file__);raw=p.read_bytes()
    need(hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()==WARM_BLOB,'warm source pin')
    s=inspect.getsource(W.warm)
    s=once(s,"    model=P.load(a.weights)","    model=P.load(a.weights)\n    strat=make_strategy(j['variant'],j['tactic_side'])")
    s=once(s,"    elif j['mode']=='replay':\n        need(ref is not None,'benchmark replay needs reference')","    elif j['mode']=='discover':\n        need(ref is None,'discovery without reference')")
    old="""            aid=int(P.greedy(row,hist,P.forecasts(x,model),P.tactics(graph,row)))
            i=len(sent)+1"""
    new="""            z=P.forecasts(x,model);t=P.tactics(graph,row)
            note,pre=note_of(P,strat,row,hist,z,t,facts,graph)
            aid=note['chosen'];i=len(sent)+1
            note.update(step=i,serial=n,request_sha256=digest(payload),canonical_sha256=digest(canonical))
            note['menu']=menu(note,row,facts,z,t,geometry(graph),pre)
            note['category']=category(note) if note['menu'] else None
            with (out/'tactic-audit.jsonl').open('ab') as af:af.write(encoded(note)+b'\\n')
            if i==step:
                atomic(out/'root-strategy.json',encoded(pre))
                atomic(out/'root-options.json',encoded(note))"""
    s=once(s,old,new)
    # The generated Python source must contain a literal backslash-n, not a newline in a bytes literal.
    s=s.replace("af.write(encoded(note)+b'\n')","af.write(encoded(note)+b'\\n')")
    s=once(s,"            if ref is not None and (j['mode'] in ('graph','replay') or i<=step):","            if ref is not None:")
    s=once(s,"        elif j['mode']=='replay':\n            old=Path(j['reference'])\n            need(records==ref,'full replay trajectory')\n            for name in ('suffix-actions.txt','terminal.txt','initial.txt','root-request.json','prefix-actions.txt'):\n                need((out/name).read_bytes()==(old/name).read_bytes(),'benchmark replay parity '+name)\n            need(not snap.exists(),'unexpected capture in benchmark replay')","        elif j['mode']=='discover':\n            need(not snap.exists(),'unexpected discovery capture')")
    ns=dict(W.__dict__,make_strategy=make_strategy,note_of=note_of,menu=menu,category=category,geometry=geometry)
    exec(compile(s,str(p)+'::ranged002','exec'),ns)
    ns['warm'](a,j)
    path=a.out/'result.json';z=load(path)
    try:
        notes=lines(a.out/'tactic-audit.jsonl');records=load(a.out/'decisions.json')
        need(len(notes)==len(records)==z['decisions'],'source trace coverage')
        for n,r in zip(notes,records):
            need(all(n[k]==r[k] for k in ('step','side','serial','chosen','actor','round','values','request_sha256','action')),'source trace')
        if j.get('reference'):
            old=Path(j['reference']);need(notes==lines(old/'tactic-audit.jsonl'),'strategy full replay trace mismatch')
            oldz=load(old/'result.json')
            need(all(z[k]==oldz[k] for k in ('decision_sha256','native_sha256','terminal')),'source terminal parity')
        z.update(audit_sha256=sha(a.out/'tactic-audit.jsonl'),variant=j['variant'],tactic_side=j['tactic_side'])
        save(path,z)
    except BaseException as e:z.update(status='FAILED',error=repr(e));save(path,z);raise

class Continuation:
    def __init__(self,j,pre,expected):
        self.j=j;self.obj=restore(pre);self.expected=expected
        self.frozen=make_strategy('control',-1)
    def choose(self,P,row,hist,z,t,facts,graph,index):
        if index==self.j['step']-1:
            natural,pre=note_of(P,self.obj,row,hist,z,t,facts,graph)
            need(natural['chosen']==self.expected['chosen'] and natural['reason']==self.expected['reason'] and
                 natural['state_before']==self.expected['state_before'] and natural['state_after']==self.expected['state_after'] and natural['canonical_sha256']==self.expected['canonical_sha256'],'restored tactic memory or natural choice')
            aid=self.j['action']
            if aid==natural['chosen']:note=natural
            else:
                self.obj,note=override(pre,natural,row,facts,z,t,geometry(graph),aid,hist)
                # Retain exactly observed stack data from the full-menu evaluation.
                note['stacks']=natural['stacks'];note['state_before']=natural['state_before']
                note['state_after']=digest(encoded(dump(self.obj)));note['canonical_sha256']=natural['canonical_sha256']
            note['continuation']=self.j['continuation'];note['root_natural_action']=natural['chosen']
            return note
        obj=self.obj if self.j['continuation']=='strategy' else self.frozen
        note,_=note_of(P,obj,row,hist,z,t,facts,graph)
        return note

def adapt(cont):
    original=W.adapted_cold;source=inspect.getsource(R.controller)
    anchor="""            if index==start:
                aid=a.action
                (slot/'root-request.json').write_bytes(payload)
                (slot/'root-render.txt').write_text(text)
            else:aid=C.choose(original,row,hist,P.forecasts(x,model),P.tactics(graph,row))"""
    replacement="""            z=P.forecasts(x,model);t=P.tactics(graph,row)
            note=CONT.choose(P,row,hist,z,t,facts,graph,index);aid=note['chosen']
            if index==start:
                need(aid==a.action,'root intervention mismatch')
                (slot/'root-request.json').write_bytes(payload)
                (slot/'root-render.txt').write_text(text)
            note.update(step=index+1,serial=n,request_sha256=digest(payload))
            with (slot/'tactic-audit.jsonl').open('ab') as af:af.write(encoded(note)+b'\\n')"""
    source=once(source,anchor,replacement)
    source=source.replace("af.write(encoded(note)+b'\n')","af.write(encoded(note)+b'\\n')")
    def factory():
        fn=original();ns=dict(R.__dict__,CONT=cont)
        exec(compile(source,str(R.__file__)+'::ranged002','exec'),ns)
        fn.__globals__['controller']=ns['controller'];return fn
    return factory

def local_metrics(notes,j):
    root=notes[0];actor=root['actor'];s=root['side'];target=root['action']['target']
    def stack(note,k):return next((v for v in note['stacks'] if v['id']==k),None)
    before=stack(root,actor);later=next((i for i,n in enumerate(notes[1:],1) if n['actor']==actor),None)
    end=notes[later] if later is not None else None
    own_next=stack(end,actor) if end else None
    immediate=notes[1] if len(notes)>1 else None
    first=stack(immediate,actor) if immediate else None
    tgt0=stack(root,target) if target else None
    tgt1=stack(immediate,target) if immediate and target else None
    between=notes[1:later] if later is not None else notes[1:]
    return dict(actor=actor,target=target,actor_hp_before=before['hp'],actor_hp_after_action=(first['hp'] if first else 0) if immediate else None,
        actor_hp_next_activation=own_next['hp'] if own_next else None,next_activation=end['step'] if end else None,
        actor_destroyed_observed=any(stack(n,actor) is None for n in notes[1:]),
        target_hp_before=tgt0['hp'] if tgt0 else None,target_hp_after_action=(tgt1['hp'] if tgt1 else 0) if immediate and tgt0 else None,
        intervening_enemy_activations=sum(n['side']!=s for n in between),
        enemy_melee_on_actor=sum(n['side']!=s and n['action']['type']==3 and n['action']['target']==actor for n in between),
        actor_hex_after_action=first['hexes'] if first else None,next_actor_action=end['action'] if end else None)
def cold(a,j):
    pkg=Path(j['package']);src=pkg/'roots/root-0';pre=load(src/'root-strategy.json');expected=load(src/'root-options.json')
    need(pre['variant']==j['variant'] and pre['side']==j['tactic_side'] and
         digest(encoded(pre))==expected['state_before'],'root strategy pin')
    W.adapted_cold=adapt(Continuation(j,pre,expected))
    if j['mode']=='parity':
        W.cold(a,j)
    else:N.execute(a,j)
    path=a.out/'result.json';z=load(path)
    try:
        notes=lines(a.out/'tactic-audit.jsonl');records=lines(a.out/'cold-decisions.jsonl')
        need(len(notes)==len(records)==z['executed'],'cold note coverage')
        for n,r in zip(notes,records):
            need(all(n[k]==r[k] for k in ('step','side','serial','chosen','actor','round','values','request_sha256','action')),'cold trace mismatch')
            if n['side']!=j['tactic_side']:need(n['chosen']==n['baseline'],'opponent changed')
        if j['mode']=='parity':
            old=lines(Path(j['reference'])/'tactic-audit.jsonl')[j['step']-1:]
            keys=('step','serial','chosen','reason','request_sha256','state_before','state_after','stacks')
            need(len(notes)==len(old) and all(all(n[k]==o[k] for k in keys) for n,o in zip(notes,old)),'full strategy memory suffix parity')
        q=load(src/'root-request.json')
        z.update(continuation=j['continuation'],tactic_side=j['tactic_side'],variant=j['variant'],category=j['category'],
                 audit_sha256=sha(a.out/'tactic-audit.jsonl'),local=local_metrics(notes,j),
                 tactic_metrics=RW.metrics(z,notes,q,j['tactic_side']))
        save(path,z)
    except BaseException as e:z.update(status='FAILED',error=repr(e));save(path,z);raise
def main():
    p=argparse.ArgumentParser()
    for k in ('runtime','weights','out','job'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args();W.clean();W.inputs(a);j=load(a.job)
    if j['mode'] in ('discover','capture','graph'):source(a,j)
    else:cold(a,j)
if __name__=='__main__':main()
