#!/usr/bin/env python3
"""Frozen NIGHT056-A/B schedule and paired inference. No held-out tuning."""
import numpy as np
from ranged001_policy import need
OLD=('base','raid','ranged','team')
VARIANTS=('g','sf','s','f')
A_SEEDS=tuple(range(998101,998165))
B_SEEDS=tuple(range(999101,999309))
def cells(names,opponents=OLD):
    return tuple(sorted({c for p in names for q in opponents for c in ((p,q),(q,p))}))
A_CELLS=cells(('ranged',)+VARIANTS)
def b_cells(winner):
    need(winner in VARIANTS,'candidate identity')
    return cells(('ranged',winner),OLD+('sf',)) if winner!='sf' else cells(('ranged',winner))
def summarize(rows,names,seeds,opponents=OLD,confirm=False):
    idx={(z['attacker'],z['defender'],z['seed']):z for z in rows}
    expected={(*c,k) for c in cells(('ranged',)+tuple(names),opponents) for k in seeds}
    need(len(idx)==len(rows) and set(idx)==expected,'exact complete grid')
    rng=np.random.default_rng(20261227)
    boot=rng.integers(0,len(seeds),(8000,len(seeds)))
    out={}
    for name in names:
        contexts=[]
        for side in (0,1):
            for opp in opponents:
                ref=('ranged',opp) if side==0 else (opp,'ranged')
                cand=(name,opp) if side==0 else (opp,name)
                aa=[idx[*ref,k] for k in seeds];bb=[idx[*cand,k] for k in seeds]
                need(all(x['pre_action_rng']==y['pre_action_rng'] for x,y in zip(aa,bb)),'matched root RNG')
                ef={}
                for k in ('own_loss','enemy_loss','win','own_shooter_remaining'):
                    x=np.array([z['metrics'][str(side)][k] for z in aa],float)
                    y=np.array([z['metrics'][str(side)][k] for z in bb],float)
                    d=100*(y-x);b=d[boot].mean(1);m=float(d.mean())
                    lo,hi=np.quantile(b,[.05,.95]);l2,h2=np.quantile(b,[.025,.975])
                    # Centered paired bootstrap approximate one-sided p for
                    # H0 delta >= -2 vs improvement >2pp; Holm below.
                    p=float((1+np.sum(b-m<=m+2))/(len(b)+1))
                    ef[k]=dict(base=float(100*x.mean()),candidate=float(100*y.mean()),mean=m,lower95=float(lo),upper95=float(hi),ci95=[float(l2),float(h2)],p_improve=p,pairs=d.tolist())
                win0=sum(z['metrics'][str(side)]['win'] for z in aa)
                win1=sum(z['metrics'][str(side)]['win'] for z in bb)
                e=ef
                c=dict(side=side,opponent=opp,base_wins=win0,candidate_wins=win1,effects=e,
                    a_gate=win1>=win0-3 and e['own_loss']['mean']<=5 and e['enemy_loss']['mean']>=-5,
                    improved=win1>=win0 and e['own_loss']['mean']<-2 and e['enemy_loss']['mean']>=-2,
                    plans={k:sum(z['plans'][str(side)].get(k,0) for z in bb) for k in ('starts','followups','overrides','start_overrides','followup_overrides','cancellations')})
                c['b_gate']=(e['own_loss']['upper95']<=2 and e['enemy_loss']['lower95']>=-2 and e['win']['lower95']>=-5 and (side==1 or e['own_shooter_remaining']['lower95']>=-5))
                contexts.append(c)
        primary=[c for c in contexts if c['opponent'] in OLD]
        order=sorted(primary,key=lambda c:c['effects']['own_loss']['p_improve'])
        reject=True
        for i,c in enumerate(order):
            reject=reject and c['effects']['own_loss']['p_improve']<=.05/(len(order)-i)
            c['holm_improved']=bool(reject and c['effects']['own_loss']['mean']<-2)
        out[name]=dict(contexts=contexts,eligible=all(c['a_gate'] for c in primary),improved=sum(c['improved'] for c in primary),
            mean_own_delta=float(np.mean([c['effects']['own_loss']['mean'] for c in primary])),
            b_gate=all(c['b_gate'] for c in primary) and sum(c['holm_improved'] for c in primary)>=2 if confirm else None)
    return out
def select(summary):
    names=[n for n in VARIANTS if summary[n]['eligible']]
    return min(names,key=lambda n:(-summary[n]['improved'],summary[n]['mean_own_delta'],VARIANTS.index(n))) if names else None
