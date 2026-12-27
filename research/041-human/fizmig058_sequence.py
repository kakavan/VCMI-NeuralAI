#!/usr/bin/env python3
"""Development-only envelope for ordinary melee/counter/crusader second hit.
Inputs are observable stack facts; no realized hit or future state in predict.
Intervals deliberately overapproximate correlations between hit rolls.
"""
import re,hashlib,json
from collections import Counter
ORDINARY={'halberdier','royalGriffin','crusader','zealot','archangel'}
COLS=('Qty','HP left','HP','Speed','Attack','Defense','Dmg (min)','Dmg (max)','Shots','Queue','State')
def need(ok,msg):
    if not ok:raise ValueError(msg)
def facts(c):
    need(tuple(c['stack_columns'])==COLS,'schema')
    s={v['id']:dict(v,**dict(zip(COLS,v['stats']))) for v in c['stacks']}
    need(len(s)==len(c['stacks']),'duplicate stack')
    return s
def hp(v):return (v['Qty']-1)*v['HP']+v['HP left'] if v else 0
def ceilq(h,u):return (h+u-1)//u
def damage(a,b,h):
    d=a['Attack']-b['Defense'];m=1+min(3.,.05*d) if d>=0 else 1-min(.7,-.025*d)
    return (max(1,int(ceilq(h[0],a['HP'])*a['Dmg (min)']*m)),max(1,int(ceilq(h[1],a['HP'])*a['Dmg (max)']*m)))
def subtract(h,d):return max(0,h[0]-d[1]),max(0,h[1]-d[0])
def split(h):
    if h[0]==0:yield (0,0)
    if h[1]>0:yield (max(1,h[0]),h[1])
def predict(c):
    a=c['action'];s=facts(c)
    if a['type']!=3:return dict(scope='not_melee')
    x,y=s[a['actor']],s[a['target']]
    if x['creature'] not in ORDINARY or y['creature'] not in ORDINARY:return dict(scope='special_unit')
    h=(hp(x),hp(x));t=(hp(y),hp(y));out=[]
    def emit(seq,ah,th):out.append(dict(sequence=seq,actor_hp=list(ah),target_hp=list(th)))
    for t1 in split(subtract(t,damage(x,y,h))):
        if t1==(0,0):emit('D',h,t1);continue
        counter=bool(y['can_retaliate'] or y['unlimited_retaliation'])
        for h1 in split(subtract(h,damage(y,x,t1)) if counter else h):
            seq='DC' if counter else 'D'
            if h1!=(0,0) and x['creature']=='crusader':
                emit(seq+'D',h1,subtract(t1,damage(x,y,h1)))
            else:emit(seq,h1,t1)
    return dict(scope='ordinary_sequence',branches=out)
def evaluate(caps,raw):
    groups=[]
    for line in raw.splitlines():
        if line.startswith('ACTION '):groups.append([])
        elif line.startswith('HIT '):
            m=re.fullmatch(r'HIT (\d+) target=(\d+) counter=([01]) ranged=([01])',line)
            need(bool(m) and bool(groups),'native HIT')
            a,b,c,r=map(int,m.groups());groups[-1].append((f'{a//7}:{a%7}',f'{b//7}:{b%7}',c,r))
    need(len(groups)==len(caps),'capture count')
    out=[]
    for i,(c,hits) in enumerate(zip(caps,groups)):
        p=predict(c);a=c['action'];need(c.get('sequence_prediction',p)==p,'pre-action prediction equality')
        row=dict(step=c['step'],scope=p['scope'],prediction=p,action=a,hits=hits,status='EXCLUDED',request_sha256=c['request_sha256'])
        if p['scope']!='ordinary_sequence':out.append(row);continue
        if i+1==len(caps):row['scope']='no_next_hp';out.append(row);continue
        b=facts(c);after=facts(caps[i+1]);x,y=a['actor'],a['target']
        row.update(actor=b[x]['creature'],target=b[y]['creature'],actual_actor_hp=hp(after.get(x)),actual_target_hp=hp(after.get(y)),
                   pre_actor_hp=hp(b[x]),pre_target_hp=hp(b[y]),retaliation=b[y]['can_retaliate'],unlimited=b[y]['unlimited_retaliation'])
        unrelated=[k for k in set(b)|set(after) if k not in (x,y) and hp(b.get(k))!=hp(after.get(k))]
        if unrelated:row.update(scope='unrelated_hp_change',unrelated=unrelated);out.append(row);continue
        sequence=''.join('D' if h==(x,y,0,0) else 'C' if h==(y,x,1,0) else '?' for h in hits)
        row['sequence']=sequence
        matching=[v for v in p['branches'] if v['sequence']==sequence]
        ok=any(v['actor_hp'][0]<=row['actual_actor_hp']<=v['actor_hp'][1] and v['target_hp'][0]<=row['actual_target_hp']<=v['target_hp'][1] for v in matching)
        row['status']='PASS' if ok else 'MISMATCH'
        row['reason']='within_envelope' if ok else 'hp_outside_envelope' if matching else 'sequence_outside_envelope'
        pos=dict(action=a,stacks=[dict(id=k,stats=v['stats'][:9],hexes=v['hexes'],can_retaliate=v['can_retaliate'],unlimited_retaliation=v['unlimited_retaliation']) for k,v in sorted(b.items())])
        row['position_sha256']=hashlib.sha256(json.dumps(pos,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
        out.append(row)
    return out
def summary(rows):
    tested=[r for r in rows if r['status']!='EXCLUDED']
    return dict(actions=len(rows),tested=len(tested),passed=sum(r['status']=='PASS' for r in tested),mismatch=sum(r['status']=='MISMATCH' for r in tested),
        distinct_positions=len({r['position_sha256'] for r in tested}),sequences=dict(Counter(r['sequence'] for r in tested)),
        excluded=dict(Counter(r['scope'] for r in rows if r['status']=='EXCLUDED')),
        mismatch_reasons=dict(Counter(r['reason'] for r in tested if r['status']=='MISMATCH')),
        first_lethal=sum(r['sequence']=='D' and r['actual_target_hp']==0 for r in tested),
        counter_lethal=sum(r['sequence']=='DC' and r['actual_actor_hp']==0 for r in tested),
        spent_no_counter=sum(not r['retaliation'] and not r['unlimited'] and 'C' not in r['sequence'] for r in tested),
        unlimited_counter=sum(r['unlimited'] and 'C' in r['sequence'] for r in tested),
        exact_final_envelopes=sum(any(v['sequence']==r['sequence'] and v['actor_hp'][0]==v['actor_hp'][1] and v['target_hp'][0]==v['target_hp'][1] for v in r['prediction']['branches']) for r in tested))
