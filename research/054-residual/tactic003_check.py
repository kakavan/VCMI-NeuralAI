#!/usr/bin/env python3
"""TACTIC003 review checks. Inference and re-aggregation only: no battles, no training.

usage: python3 -I tactic003_check.py <extracted review-evidence/tactic003-night directory>
"""
import json,sys,csv,collections,numpy as np
D=sys.argv[1]; L=lambda p:json.load(open(D+'/'+p))
pos=L('original/positions.json'); out={b['id']:b for b in L('original/outcomes.json')}
def load(p):
    m=L(p)['models']; return {r:[np.asarray(v,np.float32) for v in w] for r,w in m.items()}
def fw(x,w): return np.maximum(x@w[0]+w[1],0)@w[2]+w[3]
def fc(x,m):
    p=np.concatenate([fw(x,m[r]) for r in ('MOVE','ATTACK','DEFENSE','TEAM')],1); return np.concatenate((p,fw(p,m['COORDINATOR'])),1)
M={n:{t:load(f'original/{n}/{t}/weights.json') for t in 'AB'} for n in ('reference','ablation','candidate')}
T={}
for p in pos:
    b=out[p['id']]; E=[];O=[]
    for a in p['menu']:
        rr=[r for r in b['rows'] if r['action']==a]; assert len(rr)==8
        E.append(np.mean([r['loss'][1] for r in rr])); O.append(np.mean([r['loss'][0] for r in rr]))
    T[p['id']]=(np.array(E),np.array(O))
def pick(z,menu,m):
    best=z[:,8].max(); return min([i for i in range(len(menu)) if best-z[i,8]<=m],key=lambda i:(z[i,9],menu[i]))
print('baseline==reference greedy pick within menu (m=.005/.025)')
for m in (.005,.025):
    c=collections.Counter()
    for p in pos:
        z=fc(np.asarray(p['x'],np.float32),M['reference'][p['team']]); c[pick(z,p['menu'],m)==p['menu'].index(p['baseline'])]+=1
    print(m,dict(c))
for split in ('train','test'):
  for t in 'AB':
    rr=[p for p in pos if p['split']==split and p['team']==t]
    print(f'--- {split} {t} roots={len(rr)}')
    base=np.array([T[p['id']][0][0] for p in rr]); bo=np.array([T[p['id']][1][0] for p in rr])
    best=np.array([T[p['id']][0].max() for p in rr])
    print(f' baseline enemy {base.mean():.2f} own {bo.mean():.2f}; per-root oracle enemy {best.mean():.2f} (in-sample)')
    for n in M:
        for m in (.005,.025):
            e=[];o=[];ch=0;diff=0;up=dn=0
            for p in rr:
                x=np.asarray(p['x'],np.float32); z=fc(x,M[n][t]); k=pick(z,p['menu'],m)
                kr=pick(fc(x,M['reference'][t]),p['menu'],m)
                e.append(T[p['id']][0][k]);o.append(T[p['id']][1][k]); ch+=k!=0; diff+=k!=kr
                d=T[p['id']][0][k]-T[p['id']][0][kr]; up+=d>0;dn+=d<0
            print(f'  {n:9s} m={m} enemy {np.mean(e):.2f} own {np.mean(o):.2f} != baseline {ch}, != ref {diff} (enemy up {up}/down {dn} vs ref)')
        ok=n_=0; mse=[];dm=[];
        for p in rr:
            z=fc(np.asarray(p['x'],np.float32),M[n][t]); E,O=T[p['id']]
            mse.append(np.mean((z[:,8]-E/100)**2))
            for i in range(4):
                for j in range(i+1,4):
                    d=E[i]-E[j]
                    if abs(d)>1: n_+=1; ok+=np.sign(z[i,8]-z[j,8])==np.sign(d)
        print(f'  {n:9s} pair order acc(enemy, |d|>1pp) {ok}/{n_}={ok/max(n_,1):.3f}  RMSE z8 {100*np.mean(mse)**.5:.1f}pp')

print("=== exam and Qwen")
rep=L('original/holdout-tactic003/report.json'); b={(r['candidate'],r['team'],r['opponent'],r['seed'],r['side']):r for r in rep['battles']}
def cmp(c,ref,t,key,opp=None):
    by=collections.defaultdict(list)
    for k,r in b.items():
        if k[0]==c and k[1]==t and (opp is None or k[2]==opp): by[k[3]].append(r[key]-b[(ref,)+k[1:]][key])
    v=np.array([np.mean(x) for _,x in sorted(by.items())]); g=np.random.default_rng(1)
    s=v[g.integers(0,len(v),(20000,len(v)))].mean(1); return round(float(v.mean()),2),[round(float(q),2) for q in np.quantile(s,[.025,.975])]
for c,ref in (('ablation','reference'),('candidate','reference'),('candidate','ablation')):
    for t in 'AB': print(c,'vs',ref,t,'enemy',cmp(c,ref,t,'enemy_loss'),'own',cmp(c,ref,t,'own_loss'))
for t in 'AB':
    for o in ('attack_first','retaliation_aware','frozen'): print(' cand-ref',t,o,cmp('candidate','reference',t,'enemy_loss',o))
R=L('original/report.json')
print('source_cost',str(R['source_cost'])[:200]); print('wall',R['wall_seconds'],'branch wall',sum(c.get('wall_seconds',0) for c in R['branch_costs']))
print('qwen',str(R.get('qwen'))[:300])
for f in ('qwen-human.json','qwen-measured.json'):
    q=L('original/'+f); print(f,q['status'],'rules',len(q['rules']),'rejected',len(q.get('rejected',[])))
for e in L('original/qwen-rules-train.json'):
    t=e['train']; print(json.dumps(e['rule'],ensure_ascii=False)[:420]); print('   ->',t['applied'],t['changed'],t['verdict'],t.get('enemy_gain'),t.get('own_change'))
