#!/usr/bin/env python3
"""HUMAN003 exact unseeded recorded suffix and seeded observation-only branches."""
import argparse,inspect,json
from pathlib import Path
import snapshot001_worker as W
import native_branch003 as N
import reseed_r1c as R
import ranged002_worker as R2
from ranged005_worker import adapt
from ranged005_pair import memory,restore_pair
from ranged004_pair import Pair
from ranged003_study import legal_rows,opportunity
from human003_policy import followup
from import_human041 import atomic,encoded,digest,need
from prepare_roots_r1b import load,sha

def parity(a,j):
    original=W.adapted_cold
    source=inspect.getsource(R.controller)
    anchor='            else:aid=C.choose(original,row,hist,P.forecasts(x,model),P.tactics(graph,row))'
    need(source.count(anchor)==1,'recorded suffix controller anchor')
    source=source.replace(anchor,"            else:aid=old['chosen']",1)
    def factory():
        fn=original();ns=dict(R.__dict__)
        exec(compile(source,str(R.__file__)+'::human003-parity','exec'),ns)
        fn.__globals__['controller']=ns['controller'];return fn
    W.adapted_cold=factory
    W.cold(a,j)
    p=a.out/'result.json';z=load(p)
    ref=load(Path(j['reference'])/'decisions.json')
    need(R2.lines(a.out/'cold-decisions.jsonl')==ref[j['step']-1:],'recorded cold suffix')
    old=load(Path(j['reference'])/'result.json')
    need(z['terminal']==[ (Path(j['reference'])/'terminal.txt').read_text().splitlines()[0] ]+sorted((Path(j['reference'])/'terminal.txt').read_text().splitlines()[1:]),'recorded terminal parity')
    need(z['root_post']=={k:old['snapshot']['post'][k]['sha256'] for k in ('battle','units','randomizer')},'root post exact')
    need(z['executed']==93-j['step'],'recorded suffix length')
    z.update(mode='parity',contract_sha256=j['contract_sha256']);atomic(p,encoded(z))

class Branch:
    def __init__(self,a,j):
        self.a=a;self.j=j;self.p=restore_pair(('base','ranged'),j['defender_memory'])
        self.window=[]
    def choose(self,P,row,hist,z,t,facts,graph,index,payload,text,serial,slot):
        j=self.j;step=index+1;pre=memory(self.p)
        base=int(P.greedy(row,hist,z,t));d=R2.geometry(graph)
        chosen=base;reason=None
        if step==j['step']:
            need(row['side']==0 and row['round']==j['root_round'] and facts['actor']==j['root_actor'],'root identity')
            chosen=j['action'];reason='root_intervention'
        elif row['side']==0:
            chosen=followup(j,row,facts,z,base,step)
            if chosen!=base:reason='coordinated_followup'
        # Control attacker accepts supplied root or planned legal followup.
        # RANGED defender observes it; its only opponent-side state update
        # is initialization, already restored from the actual source prefix.
        note=self.p.choose(row,hist,z,t,facts,d,chosen)
        if row['side']==0:need(note['chosen']==chosen,'own chosen parity')
        if reason:note.update(reason=reason,baseline=base,override=note['chosen']!=base)
        meta={v['id']:dict(zip(facts['stack_columns'],v['stats'])) for v in facts['stacks']}
        for v in note['stacks']:
            f=next(x for x in facts['stacks'] if x['id']==v['id']);m=meta[v['id']]
            v.update(speed=m['Speed'],queue=m['Queue'],state=m['State'],can_retaliate=f['can_retaliate'],
                unlimited_retaliation=f['unlimited_retaliation'])
        note.update(step=step,serial=serial,request_sha256=digest(payload),memory_before=pre)
        if step<=j['step']+8:
            rows=legal_rows(row,facts,z);o=opportunity(rows,note,j['focus_target'])
            focus=j['focus_target'];root_hex=j['semantics']['end_hexes']
            o.update(step=step,chosen=note['chosen'],action=note['action'],stacks=note['stacks'],
                focus=focus,legal_focus_attacks=[r for r in rows if r['type']==3 and r['target']==focus],
                root_cells_occupants=[dict(id=v['id'],hexes=v['hexes']) for v in note['stacks'] if set(v['hexes'])&set(root_hex)])
            self.window.append(o)
            if step==j['step']:
                need(note['action']==j['semantics'],'root semantics')
                need(base==j['greedy'],'root greedy parity')
        return note

def branch(a,j):
    b=Branch(a,j);W.adapted_cold=adapt(b);N.execute(a,j)
    p=a.out/'result.json';z=load(p)
    try:
        notes=R2.lines(a.out/'tactic-audit.jsonl');records=R2.lines(a.out/'cold-decisions.jsonl')
        need(len(notes)==len(records)==z['executed'],'trace coverage')
        need(notes[0]['memory_before']==j['defender_memory'],'restored policy memory')
        for i,(n,r) in enumerate(zip(notes,records)):
            need(all(n[k]==r[k] for k in ('step','side','serial','chosen','actor','round','values','request_sha256','action')),'actual trace')
            if i:need(n['memory_before']==notes[i-1]['memory'],'memory continuity')
            if n['reason']=='coordinated_followup':
                need(j['continuation']=='coordinated' and n['side']==0 and n['round']==j['root_round'] and n['step']<=j['step']+8 and n['actor']!=j['root_actor'],'followup scope')
                target=next(v for v in n['stacks'] if v['id']==j['focus_target'])
                need(not target['can_retaliate'] and not target['unlimited_retaliation'] and n['action']['target']==j['focus_target'] and n['action']['type']==3,'followup retaliation')
        q=load(Path(j['package'])/'roots/root-0/root-request.json')
        w=b.window;need(len(w)==min(9,len(notes)),'window coverage')
        target=j['focus_target'];same=[n for n in notes[1:] if n['round']==j['root_round'] and n['side']==0 and n['actor']!=j['root_actor']]
        hits=[n for n in same if n['action']['type']==3 and n['action']['target']==target]
        def stack(n,k):return next((v for v in n['stacks'] if v['id']==k),None)
        before=stack(notes[0],target);after=stack(notes[1],target) if len(notes)>1 else None
        local=R2.local_metrics(notes,j)
        local.update(focus_target=target,focus_retaliation_before=before['can_retaliate'] if before else None,
            focus_retaliation_after=after['can_retaliate'] if after else None,
            focus_alive_after=(after is not None) if len(notes)>1 and target else None,
            same_round_other_ally_hits=len(hits),
            same_round_other_ally_hits_without_ordinary_retaliation=sum(not stack(n,target)['can_retaliate'] and not stack(n,target)['unlimited_retaliation'] for n in hits),
            coordinated_overrides=sum(n['reason']=='coordinated_followup' for n in notes))
        atomic(a.out/'opportunities.json',encoded(dict(window=w,focus_target=target)))
        z.update(mode='branch',continuation=j['continuation'],roles=j['roles'],local=local,
            metrics=R2.RW.metrics(z,notes,q,0),audit_sha256=sha(a.out/'tactic-audit.jsonl'),
            opportunities_sha256=sha(a.out/'opportunities.json'))
        atomic(p,encoded(z))
    except BaseException as e:z.update(status='FAILED',error=repr(e));atomic(p,encoded(z));raise

def main():
    p=argparse.ArgumentParser()
    for k in ('runtime','weights','out','job'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args();W.clean();W.inputs(a);j=load(a.job)
    if j['mode']=='parity':parity(a,j)
    else:branch(a,j)
if __name__=='__main__':main()
