#!/usr/bin/env python3
"""RANGED004: one independent tactic memory per side, and the predeclared summary."""
from ranged001_tempo import make_strategy
from ranged002_state import dump
from ranged001_policy import need

POLICIES=('base','raid','ranged','team')
TACTICS=POLICIES[1:]

def make(name,s):
    need(name in POLICIES and s in (0,1),'policy identity')
    return make_strategy('control',-1) if name=='base' else make_strategy(name,s)

class Pair:
    """Attacker is side 0, defender side 1. Both memories observe every decision."""
    def __init__(self,attacker,defender):
        self.names=(attacker,defender);self.sides=(make(attacker,0),make(defender,1))
    def choose(self,row,hist,z,t,facts,d,base):
        s=row['side'];need(s in (0,1),'side')
        note=self.sides[s].choose(row,hist,z,t,facts,d,base)
        # The other side must remember the move actually played, not the network's choice.
        seen=self.sides[1-s].choose(row,hist,z,t,facts,d,note['chosen'])
        need(seen['chosen']==note['chosen'],'observer changed the move')
        note.update(policies=list(self.names),policy=self.names[s],observer_reason=seen['reason'],
                    memory={str(i):dump(v) for i,v in enumerate(self.sides)})
        return note

def cell_rows(rows,attacker,defender):
    return {z['seed']:z for z in rows if z['attacker']==attacker and z['defender']==defender}

def summarize(rows,seeds,draws=4000):
    import numpy as np
    rng=np.random.default_rng(20261226)
    def ci(v):
        x=np.asarray(v,float);i=rng.integers(0,len(x),(draws,len(x)))
        return np.quantile(x[i].mean(1),[.025,.975]).tolist()
    mean=lambda v:float(sum(v)/len(v))
    cells=[]
    for a in POLICIES:
        for d in POLICIES:
            got=cell_rows(rows,a,d);m=[got[s]['metrics'] for s in seeds if s in got]
            c=dict(attacker=a,defender=d,battles=len(m))
            if m:
                c.update(attacker_wins=sum(v['0']['win'] for v in m),
                    attacker_own_loss=100*mean([v['0']['own_loss'] for v in m]),
                    attacker_enemy_loss=100*mean([v['0']['enemy_loss'] for v in m]))
            cells.append(c)
    tactics=[]
    for side in (0,1):
        for p in TACTICS:
            versus=[]
            for q in POLICIES:
                key=(lambda x:(x,q)) if side==0 else (lambda x:(q,x))
                new,ref=cell_rows(rows,*key(p)),cell_rows(rows,*key('base'))
                common=[s for s in seeds if s in new and s in ref]
                v=dict(opponent=q,pairs=len(common))
                if common:
                    pairs=[]
                    for s in common:
                        x=new[s]['metrics'][str(side)];y=ref[s]['metrics'][str(side)]
                        pairs.append(dict(seed=s,win=x['win']-y['win'],enemy=100*(x['enemy_loss']-y['enemy_loss']),
                                          own=100*(x['own_loss']-y['own_loss'])))
                    for k in ('win','enemy','own'):
                        col=[r[k] for r in pairs]
                        v[k]=dict(total=sum(col),mean=mean(col),ci95=ci(col))
                    v['not_worse']=(v['win']['total']>=0 and v['enemy']['mean']>=-1e-9 and v['own']['mean']<=1e-9)
                    v['worse_seeds']=[r['seed'] for r in pairs if r['win']<0 or (r['own']>1e-9 and r['enemy']<=1e-9)]
                versus.append(v)
            complete=all(v['pairs']==len(seeds) for v in versus)
            robust=None
            if complete:
                robust=sum(v['not_worse'] for v in versus)>=3 and all(v['win']['total']>=-2 for v in versus)
            tactics.append(dict(side=side,tactic=p,complete=complete,robust=robust,versus=versus))
    return dict(cells=cells,tactics=tactics)
