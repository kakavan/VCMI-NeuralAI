#!/usr/bin/env python3
"""Matched seed replication of two selected combinations; no selection on new outcomes."""
import numpy as np
from ranged001_policy import need
from ranged007_policy import CONTEXTS,ANCHORS,FACTORS,BITS,masks,seeds,primary_mask
METRICS=('enemy_loss','own_loss','win','own_shooter_remaining')
STATUSES=('applied','unavailable','already_natural','not_observed','disabled')
def summarize(rows,draws=4000):
    idx={(z['attacker'],z['defender'],z['focal_side'],z['seed'],z['mask']):z for z in rows}
    expected={(*c,s,m) for c in CONTEXTS for s in seeds(c) for m in masks(c)}
    need(len(idx)==len(rows) and set(idx)==expected,'exact transfer grid')
    rng=np.random.default_rng(20261226)
    result=[]
    for c in CONTEXTS:
        ss=seeds(c);ms=masks(c);side=str(c[2]);main=primary_mask(c)
        boot=rng.integers(0,len(ss),(draws,len(ss)))
        def r(s,m):return idx[(*c,s,m)]
        def v(s,m,k):return 100*float(r(s,m)['metrics'][side][k])
        def estimate(a):
            x=np.asarray(a,float);lo,hi=np.quantile(x[boot].mean(1),[.025,.975])
            return dict(mean=float(x.mean()),ci95=[float(lo),float(hi)],pairs=x.tolist())
        for s in ss:
            need(len({r(s,m)['pre_action_rng'] for m in ms})==1,'paired initial RNG')
        cells=[]
        for m in ms:
            coverage={f:{st:sum(r(s,m)['factors'][f]['status']==st for s in ss) for st in STATUSES} for f in FACTORS}
            for f in FACTORS:
                need(sum(coverage[f].values())==len(ss),'factor coverage')
                need((coverage[f]['disabled']==0) if m&BITS[f] else coverage[f]['disabled']==len(ss),'factor assignment')
            cells.append(dict(mask=m,coverage=coverage,wins=sum(r(s,m)['metrics'][side]['win'] for s in ss),
                means={k:float(np.mean([v(s,m,k) for s in ss])) for k in METRICS},
                delta={k:estimate([v(s,m,k)-v(s,0,k) for s in ss]) for k in METRICS}))
        by={x['mask']:x for x in cells};chosen=by[main];d=chosen['delta']
        enough=all(chosen['coverage'][f]['applied']>=len(ss)*.75 for f in FACTORS if main&BITS[f])
        confirmed=(enough and d['own_loss']['ci95'][1]<0 and d['enemy_loss']['ci95'][0]>-2 and chosen['wins']>=by[0]['wins'])
        screen=(enough and d['own_loss']['mean']<0 and d['enemy_loss']['mean']>=-2 and chosen['wins']>=by[0]['wins']-2)
        singles=[m for m in ms if m and m&main==m and m.bit_count()==1]
        need(len(singles)==2,'single factor controls')
        interaction={k:estimate([v(s,main,k)-v(s,singles[0],k)-v(s,singles[1],k)+v(s,0,k) for s in ss]) for k in METRICS}
        pair_controls=[dict(mask=m,delta={k:estimate([v(s,main,k)-v(s,m,k) for s in ss]) for k in METRICS}) for m in ms if m not in (0,main)]
        result.append(dict(attacker=c[0],defender=c[1],focal_side=c[2],seeds=list(ss),candidate_mask=main,cells=cells,
            anchor=c in ANCHORS,coverage_gate=enough,anchor_replication_gate=confirmed if c in ANCHORS else None,
            descriptive_transfer_screen=screen,interaction=interaction,candidate_vs_controls=pair_controls))
    return result
