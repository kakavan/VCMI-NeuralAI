#!/usr/bin/env python3
"""HUMAN004 paired development-root and complete-battle estimates."""
import numpy as np
from ranged001_policy import need
from human004_policy import OLD
ROOT_SEEDS=tuple(range(997101,997109))
BATTLE_SEEDS=tuple(range(997201,997213))
CELLS=tuple(sorted({(a,d) for p in OLD for a,d in (('ranged',p),(p,'ranged'),('h2',p),(p,'h2'))}))
ROOTS=('H005','H011','H015','H054','H076','H078')
def summary(roots,battles):
    rng=np.random.default_rng(20261226)
    def compare(ref,new,s):
        need(len(ref)==len(new)>0 and all(a['seed']==b['seed'] and a['pre_action_rng']==b['pre_action_rng'] for a,b in zip(ref,new)),'paired RNG')
        boot=rng.integers(0,len(ref),(4000,len(ref)))
        v={}
        for k in ('own_loss','enemy_loss','win','own_shooter_remaining'):
            a=np.asarray([r['metrics'][str(s)][k] for r in ref]);b=np.asarray([r['metrics'][str(s)][k] for r in new]);x=100*(b-a)
            lo,hi=np.quantile(x[boot].mean(1),[.025,.975])
            v[k]=dict(base=float(100*a.mean()),candidate=float(100*b.mean()),mean=float(x.mean()),ci95=[float(lo),float(hi)],pairs=x.tolist())
        return dict(pairs=len(ref),base_wins=sum(r['metrics'][str(s)]['win'] for r in ref),candidate_wins=sum(r['metrics'][str(s)]['win'] for r in new),
            effects=v,starts=sum(r['plans'][str(s)]['starts'] for r in new),followups=sum(r['plans'][str(s)]['followups'] for r in new),
            overrides=sum(r['plans'][str(s)]['overrides'] for r in new),games_with_plan=sum(r['plans'][str(s)]['starts']>0 for r in new))
    idx={(r['root_id'],r['seed'],r['enabled'][0]):r for r in roots}
    need(len(idx)==len(roots)==len(ROOTS)*len(ROOT_SEEDS)*2,'root schedule')
    root_results=[dict(root_id=k,**compare([idx[k,s,False] for s in ROOT_SEEDS],[idx[k,s,True] for s in ROOT_SEEDS],0)) for k in ROOTS]
    idx={(r['attacker'],r['defender'],r['seed']):r for r in battles}
    need(len(idx)==len(battles)==len(CELLS)*len(BATTLE_SEEDS),'battle schedule')
    results=[]
    for s in (0,1):
        for p in OLD:
            ref=('ranged',p) if s==0 else (p,'ranged');new=('h2',p) if s==0 else (p,'h2')
            c=compare([idx[*ref,k] for k in BATTLE_SEEDS],[idx[*new,k] for k in BATTLE_SEEDS],s)
            # Fixed engineering screen, not proof of significance. No arbitrary
            # combined score; reject severe win loss or damage/loss regression.
            e=c['effects'];c['not_worse']=(c['candidate_wins']>=c['base_wins']-1 and e['own_loss']['mean']<=2 and e['enemy_loss']['mean']>=-2)
            c['improved']=(c['candidate_wins']>=c['base_wins'] and e['own_loss']['mean']<-2 and e['enemy_loss']['mean']>=-2)
            results.append(dict(side=s,opponent=p,**c))
    return dict(roots=root_results,comparisons=results,
        candidate_screen=all(x['not_worse'] for x in results) and sum(x['improved'] for x in results)>=2 and all(sum(x['starts'] for x in results if x['side']==s)>0 for s in (0,1)),
        screen_scope='engineering candidate only; fixed B13; no promotion or training')
