#!/usr/bin/env python3
"""Fixed balanced 2^3 factorial estimates on intention-to-treat policy assignments."""
import itertools
import numpy as np
from ranged001_policy import need
from ranged006_policy import FACTORS,BITS,CONTEXTS,SEEDS
METRICS=('enemy_loss','own_loss','win','own_shooter_remaining')

def summary(rows,seeds=SEEDS,draws=4000):
    idx={(z['attacker'],z['defender'],z['focal_side'],z['seed'],z['mask']):z for z in rows}
    need(len(idx)==len(rows)==len(CONTEXTS)*len(seeds)*8,'exact factorial coverage')
    rng=np.random.default_rng(20261226)
    # Same resampled seed indices across all contrasts within this analysis.
    boot=rng.integers(0,len(seeds),(draws,len(seeds)))
    def estimates(v):
        x=np.asarray(v,float);lo,hi=np.quantile(x[boot].mean(1),[.025,.975])
        return dict(mean=float(x.mean()),ci95=[float(lo),float(hi)],pairs=x.tolist())
    result=[]
    for context in CONTEXTS:
        s=str(context[2])
        def r(seed,m):return idx[(*context,seed,m)]
        for seed in seeds:need(len({r(seed,m)['pre_action_rng'] for m in range(8)})==1,'paired initial RNG')
        def val(seed,m,k):return float(r(seed,m)['metrics'][s][k])*100
        cells=[]
        for m in range(8):
            values={k:[val(seed,m,k) for seed in seeds] for k in METRICS}
            counts={f:{st:sum(r(seed,m)['factors'][f]['status']==st for seed in seeds)
                for st in ('applied','unavailable','already_natural','not_observed','disabled')} for f in FACTORS}
            cell=dict(mask=m,enabled=[f for f in FACTORS if m&BITS[f]],coverage=counts,
                means={k:float(np.mean(v)) for k,v in values.items()},
                wins=sum(r(seed,m)['metrics'][s]['win'] for seed in seeds),
                delta={k:estimates([val(seed,m,k)-val(seed,0,k) for seed in seeds]) for k in METRICS})
            cells.append(cell)
        effects=[]
        for degree in (1,2,3):
            for fs in itertools.combinations(FACTORS,degree):
                selected=sum(BITS[f] for f in fs);outside=[m for m in range(8) if not m&selected]
                sub=[m for m in range(8) if m&selected==m]
                def contrast(seed,k):
                    return sum(sum((-1)**(degree-n.bit_count())*val(seed,m|n,k) for n in sub)
                        for m in outside)/len(outside)
                effects.append(dict(factors=list(fs),degree=degree,
                    contrasts={k:estimates([contrast(seed,k) for seed in seeds]) for k in METRICS}))
        triple=cells[7];d=triple['delta']
        enough=all(triple['coverage'][f]['applied']>=12 for f in FACTORS) if len(seeds)==16 else False
        gate=(enough and d['own_loss']['ci95'][1]<0 and d['enemy_loss']['ci95'][0]>-2 and triple['wins']>=cells[0]['wins'])
        result.append(dict(attacker=context[0],defender=context[1],focal_side=context[2],cells=cells,effects=effects,
            primary=(context==CONTEXTS[0]),triple_coverage_gate=enough,triple_candidate_gate=gate,
            gate_scope='only the TEAM attacker primary is confirmatory within this formation; no promotion'))
    return result
