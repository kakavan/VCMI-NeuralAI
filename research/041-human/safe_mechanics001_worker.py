#!/usr/bin/env python3
"""HUMAN004: unified policy root computation, replay and full-battle evaluation."""
import argparse,json,sys
from collections import Counter
from pathlib import Path
import snapshot001_worker as W
import native_branch003 as N
import ranged002_worker as R2
from ranged005_worker import adapt
from ranged003_study import legal_rows,opportunity
from safe_mechanics001_policy import Unified
from import_human041 import atomic,encoded,digest,need
from prepare_roots_r1b import load,sha

class Study:
    def __init__(self,j,capture=True):
        self.j=j;self.capture=capture;self.full_capture=capture and j.get('capture',False)
        self.core=Unified((j['attacker'],j['defender']),j['enabled'],j.get('defender_memory'))
        self.events=[]
    def choose(self,P,row,hist,z,t,facts,graph,index,payload,text,serial,slot):
        base=int(P.greedy(row,hist,z,t))
        n=self.core.choose(row,hist,z,t,facts,R2.geometry(graph),base)
        meta={v['id']:v for v in facts['stacks']}
        for v in n['stacks']:
            f=meta[v['id']];m=dict(zip(facts['stack_columns'],f['stats']))
            v.update(speed=m['Speed'],queue=m['Queue'],state=m['State'],can_retaliate=f['can_retaliate'],unlimited_retaliation=f['unlimited_retaliation'])
        actor=next(v for v in n['stacks'] if v['id']==n['actor'])
        need(actor['queue']==0 and 'A' in actor['state'],'observed queue contract')
        n.update(step=index+1,serial=serial,request_sha256=digest(payload))
        if n['guard_veto'] is not None:
            need(n['night_mode'] in ('safe','mech') and n['natural_reason']=='guard_intercept' and n['chosen']==n['natural_action'] and not n['plan_override'] and n['plan_event'] is None,'guard veto actual action')
        if n['mechanics_check'] is not None:
            m=n['mechanics_check']
            need(n['night_mode']=='mech' and n['chosen']==(m['natural_action'] if m['veto'] else m['proposed_action']),'mechanics actual action')
            if self.capture:
                folder=slot/'mechanics'/f'step-{index+1:03d}';folder.mkdir(parents=True,exist_ok=True)
                atomic(folder/'input.json',encoded(dict(row=row,facts=facts,check=m,chosen=n['chosen'])))
                atomic(folder/'root-request.json',payload);atomic(folder/'root-render.txt',text.encode())
        if n['plan_event'] and self.capture:
            rows=legal_rows(row,facts,z);plan=n['plan_after'][str(row['side'])]
            folder=slot/'captures'/f'step-{index+1:03d}'
            if self.full_capture:
                folder.mkdir(parents=True)
                atomic(folder/'root-request.json',payload);atomic(folder/'root-render.txt',text.encode())
                atomic(folder/'legal-menu.json',encoded(rows))
            event=dict(step=index+1,actor=n['actor'],side=n['side'],event=n['plan_event'],
                plan=plan,chosen=n['chosen'],natural=n['natural_action'],action=n['action'],
                legal_focus=[r for r in rows if r['type']==3 and r['target']==plan['target']],
                request_sha256=digest(payload),legal_sha256=digest(encoded(rows)),stacks=n['stacks'],
                override=n['plan_override'],mode=n['night_mode'])
            if self.full_capture:atomic(folder/'capture.json',encoded(event))
            self.events.append(event)
        return n

def first_action(runtime,weights,j):
    sys.path.insert(0,str(runtime/'native-docs/research/039-native'))
    import play_native039 as P
    src=Path(j['package'])/'roots/root-0';raw=(src/'root-request.json').read_bytes();q=json.loads(raw);text=(src/'root-render.txt').read_text()
    graph=json.loads(P.normalize(json.dumps(q['graph'],allow_nan=False).encode()))
    row=dict(side=q['side'],round=q['round'],values=q['values'],legal_ids=graph['active_action_ids'],
             action_types=q['action_types'],slots={k:P.cells(text,k) for k in P.ROWS})
    facts=P.scene(graph,row,P.board_rows(text),P.NAMES,set(row['legal_ids']))
    hist=P.previous((src/'prefix-actions.txt').read_text(),q['creature_values'],q['start_total'])
    need(len(hist)==j['step']-1,'root history')
    z=P.forecasts(P.matrix(graph,row),P.load(weights));t=P.tactics(graph,row)
    n=Study(j,capture=False).choose(P,row,hist,z,t,facts,graph,j['step']-1,raw,text,q['serial'],src)
    return n

def main():
    p=argparse.ArgumentParser()
    for k in ('runtime','weights','out','job'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args();W.clean();W.inputs(a);j=load(a.job)
    study=Study(j);W.adapted_cold=adapt(study);N.execute(a,j)
    path=a.out/'result.json';z=load(path)
    try:
        notes=R2.lines(a.out/'tactic-audit.jsonl');records=R2.lines(a.out/'cold-decisions.jsonl')
        need(len(notes)==len(records)==z['executed'],'trace coverage')
        need(notes[0]['chosen']==j['action'],'root choice')
        for i,(n,r) in enumerate(zip(notes,records)):
            need(all(n[k]==r[k] for k in ('step','side','serial','chosen','actor','round','values','request_sha256','action')),'actual trace')
            if i:
                need(n['memory_before']==notes[i-1]['memory'],'old tactic memory chain')
                need(n['plan_before']==notes[i-1]['plan_after'],'plan memory chain')
            if not j['enabled'][n['side']]:
                need(not n['plan_event'] and n['chosen']==n['natural_action'],'disabled module changed policy')
            if n['plan_event']=='h2_followup':
                target=n['plan_after'][str(n['side'])]['target'];v=next(v for v in n['stacks'] if v['id']==target)
                need(n['action']['type']==3 and n['action']['target']==target and not v['can_retaliate'] and not v['unlimited_retaliation'],'observed spent retaliation')
        q=load(Path(j['package'])/'roots/root-0/root-request.json')
        per={str(s):R2.RW.metrics(z,notes,q,s) for s in (0,1)}
        need(abs(per['0']['own_loss']-z['own_loss'])<1e-12 and abs(per['0']['enemy_loss']-z['enemy_loss'])<1e-12,'outcome orientation')
        need(len(study.events)==sum(n['plan_event'] is not None for n in notes),'plan event coverage')
        for e in study.events if study.full_capture else []:
            folder=a.out/'captures'/f"step-{e['step']:03d}"
            need(sha(folder/'root-request.json')==e['request_sha256'] and sha(folder/'legal-menu.json')==e['legal_sha256'],'plan capture digest')
            need(load(folder/'capture.json')==e,'plan capture identity')
        atomic(a.out/'opportunities.json',encoded(study.events))
        z.update(attacker=j['attacker'],defender=j['defender'],enabled=j['enabled'],phase=j['phase'],
            metrics=per,plans={str(s):dict(starts=sum(n['plan_event']=='h2_start' and n['side']==s for n in notes),
                    followups=sum(n['plan_event']=='h2_followup' and n['side']==s for n in notes),
                    overrides=sum(n['plan_override'] and n['side']==s for n in notes),
                    start_overrides=sum(n['plan_event']=='h2_start' and n['plan_override'] and n['side']==s for n in notes),
                    followup_overrides=sum(n['plan_event']=='h2_followup' and n['plan_override'] and n['side']==s for n in notes),
                    cancellations=sum(n['plan_cancelled'] is not None and n['side']==s for n in notes)) for s in (0,1)},
            guard_vetoes={str(s):sum(n['guard_veto'] is not None and n['side']==s for n in notes) for s in (0,1)},
            mechanics_checks={str(s):sum(n['mechanics_check'] is not None and n['side']==s for n in notes) for s in (0,1)},
            mechanics_reasons={str(s):dict(Counter(n['mechanics_check']['reason'] for n in notes if n['mechanics_check'] is not None and n['side']==s)) for s in (0,1)},
            mechanics_vetoes={str(s):sum(n['mechanics_check'] is not None and n['mechanics_check']['veto'] and n['side']==s for n in notes) for s in (0,1)},
            audit_sha256=sha(a.out/'tactic-audit.jsonl'),opportunities_sha256=sha(a.out/'opportunities.json'))
        for s in ('0','1'):
            need(sum(z['mechanics_reasons'][s].values())==z['mechanics_checks'][s],'mechanics reasons coverage')
            need(z['mechanics_reasons'][s].get('static_threat_upper_bound_reduction',0)==z['mechanics_vetoes'][s],'mechanics veto coverage')
        atomic(path,encoded(z))
    except BaseException as e:z.update(status='FAILED',error=repr(e));atomic(path,encoded(z));raise
if __name__=='__main__':main()
