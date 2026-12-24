"""Selection uses only screening outcomes; independent holdout decides verdict."""
from math import isfinite


def select(report):
    seeds=report['seeds']
    names=set(report['candidates'])
    assert len(seeds)==8 and len(set(seeds))==8 and 'baseline' in names
    assert len(names)==9 and not report['initial_mismatch_seeds']
    rows=report['battles']
    keys=lambda r:(r['candidate'],r['team'],r['opponent'],r['seed'],r['side'])
    index={keys(r):r for r in rows}
    expected={(c,t,o,s,k) for c in names for t in ('A','B') for o in ('attack_first','retaliation_aware','frozen') for s in seeds for k in (0,1)}
    assert set(index)==expected and len(rows)==len(index)
    selected={}; ranking={}
    for team in ('A','B'):
        scores=[]
        for name in sorted(names-{'baseline'}):
            enemy=[];own=[];caps=0
            for key,r in index.items():
                if key[:2]!=(name,team):continue
                b=index[('baseline',*key[1:])]
                if r['status']!='COMPLETE' or b['status']!='COMPLETE':caps+=1;continue
                assert all(isfinite(x) and 0<=x<=100 for x in (r['enemy_loss'],r['own_loss'],b['enemy_loss'],b['own_loss']))
                enemy.append(r['enemy_loss']-b['enemy_loss']);own.append(r['own_loss']-b['own_loss'])
            if caps or not enemy:continue
            scores.append(dict(candidate=name,enemy_gain=sum(enemy)/len(enemy),own_change=sum(own)/len(own),enemy_all_equal=all(abs(x)<=1e-9 for x in enemy)))
        scores.sort(key=lambda x:(-x['enemy_gain'],x['own_change'],x['candidate']))
        ranking[team]=scores
        if scores:
            top=scores[0]
            if top['enemy_gain']>0 or (top['enemy_all_equal'] and top['own_change']<0):selected[team]=top['candidate']
    return selected,ranking
