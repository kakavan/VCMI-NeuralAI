#!/usr/bin/env python3
"""FIZMIG059: observable next activation after WAIT/MOVE/DEFEND.
Fixed B13, ordinary turn phases. No attack casualty prediction or hidden RNG.
A=still eligible in current round, W=may wait, inferred from observations.
"""
from collections import Counter
import hashlib,json
from fizmig058_sequence import facts,need
def active(c):
    s=facts(c)
    v=sorted([x for x in s.values() if 'A' in x['State']],key=lambda x:x['Queue'])
    return s,v
def contract(c):
    s,v=active(c)
    if not v:return False
    normal=[x for x in v if 'W' in x['State']]
    waiting=[x for x in v if 'W' not in x['State']]
    return (v[0]['id']==c['actor'] and v[0]['Queue']==0 and len({x['Queue'] for x in v})==len(v)
            and v==normal+waiting
            and all(a['Speed']>=b['Speed'] for a,b in zip(normal,normal[1:]))
            and all(a['Speed']<=b['Speed'] for a,b in zip(waiting,waiting[1:])))
def predict(c):
    s,v=active(c);k=c['action']['type'];actor=c['actor'];rnd=c['round']
    if not contract(c):return dict(scope='queue_contract_mismatch')
    if k not in (0,1,2):return dict(scope='attack_excluded')
    if k==0:
        if 'W' not in v[0]['State']:return dict(scope='wait_contract_mismatch')
        normal=[x for x in v[1:] if 'W' in x['State']]
        if normal:pool=[normal[0]['id']];tag='wait_normal_remaining'
        else:
            speed=min(x['Speed'] for x in v)
            pool=sorted(x['id'] for x in v if x['Speed']==speed);tag='wait_phase_boundary'
            # Equal-speed tie at the WAIT boundary is deliberately a set,
            # not a claimed deterministic choice.
    elif len(v)>1:pool=[v[1]['id']];tag='nonattack_same'
    else:
        speed=max(x['Speed'] for x in s.values())
        fastest=sorted(x['id'] for x in s.values() if x['Speed']==speed)
        opposite=[x for x in fastest if x[0]!=actor[0]]
        pool=[min(opposite or fastest)];rnd+=1;tag='next_round'
    return dict(scope=tag,actors=pool,round=rnd)
def evaluate(caps):
    out=[]
    for i,c in enumerate(caps):
        pred=predict(c);good=contract(c)
        need(c.get('queue_prediction',pred)==pred,'pre-action queue prediction')
        row=dict(step=c['step'],actor=c['actor'],round=c['round'],action=c['action'],request_sha256=c['request_sha256'],prediction=pred,queue_contract=good,status='EXCLUDED')
        if not good or pred['scope']=='wait_contract_mismatch':
            row.update(status='MISMATCH',reason='queue_contract')
        elif pred['scope']=='attack_excluded':row['reason']='attack_excluded'
        elif i+1==len(caps):row['reason']='no_next_observation'
        else:
            n=caps[i+1];row.update(actual_actor=n['actor'],actual_round=n['round'])
            row['status']='PASS' if n['actor'] in pred['actors'] and n['round']==pred['round'] else 'MISMATCH'
            row['reason']='next_activation'
            s,v=active(c)
            row['position_sha256']=hashlib.sha256(json.dumps(dict(actor=c['actor'],round=c['round'],action=c['action'],stacks=sorted(c['stacks'],key=lambda x:x['id'])),sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
            row['immediate_wait_return']=c['action']['type']==0 and n['actor']==c['actor'] and n['round']==c['round']
            row['cross_round_same_actor']=n['actor']==c['actor'] and n['round']==c['round']+1
        out.append(row)
    return out
def summary(rows):
    tested=[r for r in rows if r['reason']=='next_activation']
    return dict(observations=len(rows),queue_contract_failures=sum(not r['queue_contract'] for r in rows),
                mismatch=sum(r['status']=='MISMATCH' for r in rows),tested=len(tested),passed=sum(r['status']=='PASS' for r in tested),
                distinct_positions=len({r['position_sha256'] for r in tested}),cases=dict(Counter(r['prediction']['scope'] for r in tested)),
                ambiguous=sum(len(r['prediction']['actors'])>1 for r in tested),
                immediate_wait_return=sum(r['immediate_wait_return'] for r in tested),
                cross_round_same_actor=sum(r['cross_round_same_actor'] for r in tested),
                excluded=dict(Counter(r['reason'] for r in rows if r['status']=='EXCLUDED')))
