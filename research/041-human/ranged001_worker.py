#!/usr/bin/env python3
"""Run the RANGED001 policy through the verified R1C initial-snapshot continuation."""
import argparse,inspect,json,sys
from pathlib import Path
import snapshot001_worker as W
import native_branch003 as N
import reseed_r1c as R
from import_human041 import atomic,encoded,digest,need,STACK
from prepare_roots_r1b import load,sha
from ranged001_policy import Strategy,SHOOTERS,slot,side
from ranged001_tempo import make_strategy
from collections import Counter

def observe(P,strategy,row,hist,z,t,facts,graph):
    from castle_tactics007 import geometry,edges
    _,dist=geometry(tuple(sorted((a,b) for a,b,_ in edges(graph,('Hex','Adjacent','Hex')))))
    base=int(P.greedy(row,hist,z,t))
    note=strategy.choose(row,hist,z,t,facts,dist,base)
    # The audit is observational only; speed and current queue are never seed-derived.
    meta={v['id']:dict(zip(facts['stack_columns'],v['stats'])) for v in facts['stacks']}
    for v in note['stacks']:
        v.update(speed=meta[v['id']]['Speed'],queue=meta[v['id']]['Queue'],state=meta[v['id']]['State'])
    return note

def adapt(strategy):
    original=W.adapted_cold
    source=inspect.getsource(R.controller)
    anchor="""            if index==start:
                aid=a.action
                (slot/'root-request.json').write_bytes(payload)
                (slot/'root-render.txt').write_text(text)
            else:aid=C.choose(original,row,hist,P.forecasts(x,model),P.tactics(graph,row))"""
    replacement="""            z=P.forecasts(x,model)
            tactical=P.tactics(graph,row)
            note=OBSERVE(P,STRATEGY,row,hist,z,tactical,facts,graph)
            aid=note['chosen']
            if index==start:
                need(aid==a.action,'predeclared root choice mismatch')
                (slot/'root-request.json').write_bytes(payload)
                (slot/'root-render.txt').write_text(text)
            note.update(step=index+1,serial=n,request_sha256=digest(payload))
            with (slot/'tactic-audit.jsonl').open('ab') as af:af.write(encoded(note)+b'\\n')"""
    need(source.count(anchor)==1,'R1C policy controller anchor')
    # W.adapted_cold verifies original source blob and reuses the rest of the cold checks.
    def factory():
        fn=original()
        ns=dict(R.__dict__,OBSERVE=observe,STRATEGY=strategy)
        exec(compile(source.replace(anchor,replacement,1),str(R.__file__)+'::ranged001','exec'),ns)
        fn.__globals__['controller']=ns['controller']
        return fn
    return factory

def first_action(runtime,weights,package,variant,s):
    sys.path.insert(0,str(runtime/'native-docs/research/039-native'))
    import play_native039 as P
    src=package/'roots/root-0';q=load(src/'root-request.json')
    text=(src/'root-render.txt').read_text()
    graph=json.loads(P.normalize(json.dumps(q['graph'],allow_nan=False).encode()))
    row=dict(side=q['side'],round=q['round'],values=q['values'],legal_ids=graph['active_action_ids'],
             action_types=q['action_types'],slots={k:P.cells(text,k) for k in P.ROWS})
    hist=P.previous((src/'prefix-actions.txt').read_text(),q['creature_values'],q['start_total'])
    need(not hist,'initial root only')
    facts=P.scene(graph,row,P.board_rows(text),P.NAMES,set(row['legal_ids']))
    x=P.matrix(graph,row);z=P.forecasts(x,P.load(weights))
    return observe(P,make_strategy(variant,s),row,hist,z,P.tactics(graph,row),facts,graph)

def sorties(notes,s):
    result=[]
    for i,n in enumerate(notes):
        if n['side']!=s or n['reason'] not in ('raid_shooter','tempo_shooter_raid'):continue
        actor=n['actor'];v=next(x for x in n['stacks'] if x['id']==actor)
        later=next((j for j in range(i+1,len(notes)) if notes[j]['actor']==actor),None)
        between=notes[i+1:later] if later is not None else notes[i+1:]
        nextn=notes[later] if later is not None else None
        observed=next((x for x in nextn['stacks'] if x['id']==actor),None) if nextn else None
        returns=nextn is not None and nextn['reason'] in ('raid_return_home','raid_return_partial','tempo_return_home','tempo_return_partial')
        # If no further activation was observed, do not impute a retreat.
        post=next((x for x in notes[later+1]['stacks'] if x['id']==actor),None) if returns and later+1<len(notes) else None
        result.append(dict(actor=actor,round=n['round'],step=n['step'],target=n['action']['target'],
            speed=v['speed'],hp_before=v['hp'],hp_next=observed['hp'] if observed else None,
            hp_after_return=post['hp'] if post else None,next_activation=nextn['step'] if nextn else None,
            next_round=nextn['round'] if nextn else None,enemy_activations=sum(x['side']!=s for x in between),
            faster_or_equal_enemy_activations=sum(x['side']!=s and next(y['speed'] for y in x['stacks'] if y['id']==x['actor'])>=v['speed'] for x in between),
            enemy_melee_on_raider=sum(x['side']!=s and x['action']['type']==3 and x['action']['target']==actor for x in between),
            return_action=nextn['reason'] if returns else None,observed_return_hexes=post['hexes'] if post else None,
            raid_risk=n.get('tempo',{}).get('risk'),return_risk=nextn.get('tempo',{}).get('risk') if returns else None))
    return result

def metrics(z,notes,q,s):
    final={}
    for l in z['terminal'][1:]:
        m=STACK.fullmatch(l);need(m is not None,'terminal stack')
        uid,ss,name,count,h=m.groups();final[f'{ss}:{int(uid)%7}']=int(count)
    vals=q['creature_values'];start=q['start_total']/2
    own=sum(final[f'{s}:{i}']*vals[i] for i in range(7))
    enemy=sum(final[f'{1-s}:{i}']*vals[i] for i in range(7))
    shooter_initial=sum([70*vals[1],20*vals[4]])
    def shooter_value(t):return sum(final[f'{t}:{i}']*vals[i] for i in SHOOTERS)
    def supremacy():
        for n in notes:
            enemy_sh=[v for v in n['stacks'] if side(v['id'])==1-s and slot(v['id']) in SHOOTERS]
            own_sh=[v for v in n['stacks'] if side(v['id'])==s and slot(v['id']) in SHOOTERS]
            if not enemy_sh and any(v['shots']>0 for v in own_sh):
                return dict(step=n['step'],round=n['round'],own_shooter_qty=sum(v['qty'] for v in own_sh),
                    own_shooter_value=sum(v['qty']*vals[slot(v['id'])] for v in own_sh),
                    own_archangel_qty=next((v['qty'] for v in n['stacks'] if v['id']==f'{s}:6'),0))
        return None
    own_notes=[n for n in notes if n['side']==s];opp=[n for n in notes if n['side']==1-s]
    return dict(win=int(int(z['terminal'][0].split()[0])==s),enemy_loss=1-enemy/start,own_loss=1-own/start,
        own_shooter_remaining=shooter_value(s)/shooter_initial,enemy_shooter_remaining=shooter_value(1-s)/shooter_initial,
        archangel_remaining=final[f'{s}:6'],supremacy=supremacy(),reasons=dict(Counter(n['reason'] for n in own_notes)),
        overrides=sum(n['override'] for n in own_notes),decisions=len(own_notes),opponent_moves=sum(n['action']['type']==2 for n in opp),
        opponent_guard_moves=sum(n['action']['type']==2 and n['base_guard'] for n in opp),
        non_archangel_melee_moves_forward=sum(n['action']['type'] in (2,3) and slot(n['actor']) not in (1,4,6)
            and n['action']['end_hexes'] and max((h%15 if s==0 else 14-h%15) for h in n['action']['end_hexes'])>5 for n in own_notes),
        sorties=sorties(notes,s),final_counts=final)

def main():
    p=argparse.ArgumentParser()
    for k in ('runtime','weights','out','job'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args();W.clean();W.inputs(a);j=load(a.job)
    strategy=make_strategy(j['variant'],j['tactic_side'])
    W.adapted_cold=adapt(strategy)
    N.execute(a,j)
    path=a.out/'result.json';z=load(path)
    try:
        notes=[json.loads(l) for l in (a.out/'tactic-audit.jsonl').read_text().splitlines()]
        records=[json.loads(l) for l in (a.out/'cold-decisions.jsonl').read_text().splitlines()]
        need(len(notes)==len(records)==z['executed'],'strategy trace coverage')
        for n,r in zip(notes,records):
            need(all(n[k]==r[k] for k in ('step','side','serial','chosen','actor','round','values','request_sha256','action')),'strategy/actual trace mismatch')
            if n['side']!=j['tactic_side']:need(n['chosen']==n['baseline'] and not n['override'],'opponent changed')
        q=load(Path(j['package'])/'roots/root-0/root-request.json')
        per={str(s):metrics(z,notes,q,s) for s in (0,1)}
        need(abs(per['0']['own_loss']-z['own_loss'])<1e-12 and abs(per['0']['enemy_loss']-z['enemy_loss'])<1e-12,'outcome orientation')
        z.update(variant=j['variant'],tactic_side=j['tactic_side'],metrics=per,audit_sha256=sha(a.out/'tactic-audit.jsonl'))
        atomic(path,encoded(z))
    except BaseException as e:
        z.update(status='FAILED',error=repr(e));atomic(path,encoded(z));raise
if __name__=='__main__':main()
