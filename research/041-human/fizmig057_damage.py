#!/usr/bin/env python3
"""FIZMIG057: observable ordinary melee first-hit bounds, no model changes.
FizMiG 2.94 p514, KB-DAMAGE-001/002. This is a hypothesis for pinned
hero-free B13, not the complete VCMI damage calculator.
"""
import re
from collections import Counter
import hashlib,json

ORDINARY={'halberdier','royalGriffin','crusader','zealot','archangel'}
NATIVE_TYPES={0:6,1:7,2:5,3:8,4:9}
ACTION=re.compile(r"^ACTION \{BattleAction: side '([01])', stackNumber '(\d+)', actionType '(\d+)', actionSubtype '-?\d+', target \{[^}]*\}\} valid=1$")
STACK=re.compile(r'(\d+):([01]):core:(\w+):(\d+)@(-?\d+)')
HIT=re.compile(r'HIT (\d+) target=(\d+) counter=([01]) ranged=([01])')
COLS=('Qty','HP left','HP','Speed','Attack','Defense','Dmg (min)','Dmg (max)','Shots','Queue','State')
def need(ok,msg):
    if not ok:raise ValueError(msg)
def encoded(z):return json.dumps(z,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def digest(z):return hashlib.sha256(encoded(z)).hexdigest()
def unit_id(n):
    n=int(n);need(0<=n<14,'B13 unit ID')
    return f'{n//7}:{n%7}'
def hp(v):
    if v is None:return 0
    q=v['Qty'];h=v['HP'];top=v['HP left']
    need(type(q) is int and type(h) is int and type(top) is int and q>0 and 1<=top<=h,'living stack HP')
    return (q-1)*h+top
def stacks(c):
    need(tuple(c['stack_columns'])==COLS,'render schema')
    out={v['id']:dict(v,**dict(zip(COLS,v['stats']))) for v in c['stacks']}
    need(len(out)==len(c['stacks']),'duplicate living unit')
    for k,v in out.items():
        hp(v);need(k in {unit_id(n) for n in range(14)} and len(v['stats'])==len(COLS),'stack identity/schema')
    return out
def bounds(a,b):
    # FIZMIG057.1: preserve the rational endpoints for comparison, but
    # test IEEE-754 binary64 multiplication then truncation as observed
    # in the pinned engine. This is a hypothesis, not a source-code proof.
    # Attack/Defense are CURRENT rendered stats (DEFEND included if present).
    # No separate guessed bonuses. Champion charge and marksman melee
    # penalty excluded; hero/spell/luck/morale modifications outside scope.
    n=a['Qty'];lo=a['Dmg (min)'];hi=a['Dmg (max)']
    d=a['Attack']-b['Defense']
    need(all(type(x) is int for x in (n,lo,hi,d)) and n>=1 and 1<=lo<=hi,'damage inputs')
    num=min(800,200+10*d) if d>=0 else max(60,200+5*d)
    rational=[max(1,n*v*num//200) for v in (lo,hi)]
    multiplier=1+min(3.,.05*d) if d>=0 else 1-min(.7,-.025*d)
    raw=[max(1,int(n*v*multiplier)) for v in (lo,hi)]
    target=hp(b)
    return dict(raw=raw,mathematical_raw=rational,rounding='binary64_then_truncate',multiplier=multiplier,
                effective=[min(target,v) for v in raw],attack_defense_delta=d,
                multiplier_numerator=num,multiplier_denominator=200,target_hp=target,
                lethal_lower_bound=raw[0]>=target,lethal_upper_bound=raw[1]>=target)
def prediction(c):
    a=c['action'];s=stacks(c)
    if a['type']!=3:return dict(scope='not_melee')
    v=s[a['actor']];w=s[a['target']]
    if v['creature'] not in ORDINARY:return dict(scope='special_attacker_excluded',creature=v['creature'])
    return dict(scope='ordinary_melee_first_hit',**bounds(v,w))
def groups(raw):
    out=[]
    for l in raw.splitlines():
        if l.startswith('ACTION '):
            h,*ss=l.split(' | ');m=ACTION.fullmatch(h);need(m is not None,'native action syntax')
            side,uid,k=map(int,m.groups());actor=unit_id(uid);need(int(actor[0])==side,'native actor side')
            units={}
            for x in ss:
                v=STACK.fullmatch(x);need(v is not None,'native stack syntax')
                u,s,name,q,hex0=v.groups();key=unit_id(u)
                need(key not in units and key[0]==s,'native stack identity')
                units[key]=dict(creature=name,qty=int(q),native_hex=int(hex0))
            need(len(units)==14,'native B13 stack coverage')
            out.append(dict(actor=actor,type=k,units=units,hits=[]))
        elif l.startswith('HIT '):
            m=HIT.fullmatch(l);need(out and m is not None,'native HIT syntax')
            actor,target,counter,ranged=m.groups()
            out[-1]['hits'].append(dict(actor=unit_id(actor),target=unit_id(target),counter=int(counter),ranged=int(ranged)))
    return out
def evaluate(captures,native,terminal=None):
    """Effective HP lost over the action, not the engine's uncapped roll.
    Only a single direct melee HIT on primary target and no other hit on
    that target makes its HP delta uniquely attributable to that first hit.
    Actual HIT sequence used only for evaluation eligibility, never as input.
    """
    g=groups(native);need(len(g)==len(captures)>0,'action/capture coverage')
    out=[]
    for i,(c,x) in enumerate(zip(captures,g)):
        a=c['action'];before=stacks(c);pred=prediction(c)
        need(c['step']==i+1 and c['actor']==a['actor']==x['actor'] and NATIVE_TYPES[a['type']]==x['type'],'actual action identity')
        need(c.get('prediction',pred)==pred,'pre-action prediction equality')
        for k,v in x['units'].items():
            b=before.get(k)
            need((b is None and v['qty']==0) or (b is not None and b['Qty']==v['qty'] and b['creature']==v['creature']),'native before quantity/creature')
        row=dict(step=c['step'],round=c['round'],side=c['side'],chosen=c['chosen'],request_sha256=c['request_sha256'],
                 action=a,prediction=pred,hits=x['hits'],status='EXCLUDED',reason=pred['scope'])
        if pred['scope']!='ordinary_melee_first_hit':
            out.append(row);continue
        row.update(attacker=before[a['actor']]['creature'],target=before[a['target']]['creature'],actor_qty=before[a['actor']]['Qty'])
        direct=[h for h in x['hits'] if h['counter']==0]
        if len(direct)!=1 or direct[0]!=dict(actor=a['actor'],target=a['target'],counter=0,ranged=0) or x['hits'][0]!=direct[0]:
            row['reason']='multiple_or_nonprimary_direct_hits';out.append(row);continue
        if any(h['target']==a['target'] for h in x['hits'][1:]) or any(h['actor']!=a['target'] or h['target']!=a['actor'] or h['counter']!=1 or h['ranged']!=0 for h in x['hits'][1:]):
            row['reason']='nonisolated_hit_sequence';out.append(row);continue
        if i+1==len(captures):
            row['reason']='no_next_observed_hp';out.append(row);continue
        after=stacks(captures[i+1])
        need(set(after)<=set(before),'unexpected new living stack')
        unrelated=[k for k in before if k not in (a['actor'],a['target']) and hp(before[k])!=hp(after.get(k))]
        if unrelated:
            row.update(reason='unrelated_hp_change',unrelated=unrelated);out.append(row);continue
        actual=hp(before[a['target']])-hp(after.get(a['target']))
        lo,hi=pred['effective']
        # A zero/negative delta is a failure, not silently excluded.
        ok=lo<=actual<=hi
        position=dict(stacks=[dict(id=k,stats=v['stats'][:9],hexes=v['hexes'],can_retaliate=v['can_retaliate'],unlimited_retaliation=v['unlimited_retaliation']) for k,v in sorted(before.items())],action=a)
        row.update(status='PASS' if ok else 'MISMATCH',reason='observed_single_direct_hit',actual_hp_loss=actual,
                   target_hp_after=hp(after.get(a['target'])),actor_hp_after=hp(after.get(a['actor'])),
                   next_request_sha256=captures[i+1]['request_sha256'],position_sha256=digest(position),
                   fixed_raw_damage=pred['raw'][0]==pred['raw'][1],clipped_lethal=actual==pred['target_hp'])
        out.append(row)
    return out

def summarize(rows):
    tested=[r for r in rows if r['status']!='EXCLUDED'];bad=[r for r in tested if r['status']!='PASS']
    by=Counter(r['attacker'] for r in tested)
    return dict(actions=len(rows),tested=len(tested),passed=len(tested)-len(bad),mismatches=len(bad),
        distinct_positions=len({r['position_sha256'] for r in tested}),by_attacker=dict(by),
        excluded=dict(Counter(r['reason'] for r in rows if r['status']=='EXCLUDED')),
        fixed_raw_damage=sum(r['fixed_raw_damage'] for r in tested),lethal_clipped=sum(r['clipped_lethal'] for r in tested),
        positive_ad=sum(r['prediction']['attack_defense_delta']>0 for r in tested),
        zero_ad=sum(r['prediction']['attack_defense_delta']==0 for r in tested),
        negative_ad=sum(r['prediction']['attack_defense_delta']<0 for r in tested),
        rounding_case_2=sum(r['attacker']=='archangel' and r['target']=='royalGriffin' and r['actor_qty']==2 and r['prediction']['attack_defense_delta']==21 and r['prediction']['target_hp']>=205 for r in tested),
        rounding_case_4=sum(r['attacker']=='archangel' and r['target']=='royalGriffin' and r['actor_qty']==4 and r['prediction']['attack_defense_delta']==21 and r['prediction']['target_hp']>=410 for r in tested))
