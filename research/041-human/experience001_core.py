#!/usr/bin/env python3
"""Experience V1: observable action features, paired outcome learning."""
import hashlib,json,math,sqlite3
import numpy as np
SCHEMA=1
UTILITY=np.array([2.,1.,.5])
MAX_OVERRIDES=3
def need(ok,msg):
    if not ok:raise ValueError(msg)
def encoded(v):return json.dumps(v,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def digest(v):return hashlib.sha256(encoded(v)).hexdigest()
def empty():return dict(schema=SCHEMA,kind='fallback',generation=0)
COUNTS=(100,70,50,30,20,10,5)
def features(row,facts,z,t,n,ids):
    s=row['side'];a=facts['actor'];st={v['id']:dict(v,**dict(zip(facts['stack_columns'],v['stats']))) for v in facts['stacks']}
    def pos(h):
        if not h:return [0.,0.]
        x=sum(i%15 for i in h)/len(h)/14
        return [x if s==0 else 1-x,sum(i//15 for i in h)/len(h)/10]
    def unit(v,slot):
        if v is None:return [0.]*11
        return [1.,((v['Qty']-1)*v['HP']+v['HP left'])/(COUNTS[slot]*v['HP']),v['Qty']/COUNTS[slot],
                v['HP left']/v['HP'],(v['Shots'] or 0)/24,v['Speed']/18,
                (v['Queue'] if isinstance(v['Queue'],int) else 20)/20,float('A' in v['State']),
                float(v['can_retaliate']),*pos(v['hexes'])]
    ctx=[min(row['round'],20)/20.,float(s),len(row['legal_ids'])/300.]
    for side in (s,1-s):
        for slot in range(7):ctx+=unit(st.get(f'{side}:{slot}'),slot)
    ctx += [float(a.endswith(':'+str(i))) for i in range(7)]
    pre=n['memory_before'][str(s)]
    ctx += [float(bool(pre.get('pending'))),float(pre.get('waited')==row['round'])]
    ctx += [float(n['action']['type']==i) for i in range(5)]
    out={}
    for aid in ids:
        x=facts['actions'][str(aid)];i=row['legal_ids'].index(aid);target=x['target']
        dest=x['end_hexes'] or st[a]['hexes'];target_slot=int(target.split(':')[1]) if target else -1
        v=ctx+[float(x['type']==k) for k in range(5)]+[float(target_slot==k) for k in range(7)]
        v+=pos(dest)+[float(aid==n['chosen'])]
        v+=np.asarray(z[i],dtype=float).reshape(-1).tolist()+np.asarray(t[i],dtype=float).reshape(-1).tolist()
        need(all(math.isfinite(x) for x in v),'nonfinite observation')
        out[str(aid)]=v
    return out
def predict(model,x):
    x=np.asarray(x,dtype=float)
    if model['kind']=='fallback':return np.zeros((len(x),3))
    need(model['schema']==SCHEMA and x.shape[1]==len(model['mean']),'feature schema mismatch')
    x=np.clip((x-np.array(model['mean']))/np.array(model['scale']),-8,8)
    return np.tanh(x@np.array(model['w1'])+np.array(model['b1']))@np.array(model['w2'])
def choose(model,menu,natural):
    ids=sorted(map(int,menu));need(natural in ids,'natural missing')
    if model['kind']=='fallback':return natural
    v=predict(model,[menu[str(i)] for i in ids]);d=v-v[ids.index(natural)]
    rank=[(float(d[i]@UTILITY),aid) for i,aid in enumerate(ids)
          if aid!=natural and d[i,0]>=-.03 and d[i,1]>=-.02 and d[i]@UTILITY>=.05]
    return max(rank,key=lambda p:(p[0],-p[1]))[1] if rank else natural
def split(group):
    # All contexts sharing a source seed stay together. Two of eight seeds
    # per generation reserved for validation, fixed before outcomes.
    return int(group.rsplit(':',1)[-1])%4==0
def fit(rows,generation,incumbent_sha):
    tr=[r for r in rows if not split(r['group'])];va=[r for r in rows if split(r['group'])]
    info=dict(pairs=len(rows),train=len(tr),validation=len(va),
              train_groups=len({r['group'] for r in tr}),validation_groups=len({r['group'] for r in va}))
    if len(tr)<64 or len(va)<16 or info['train_groups']<6 or info['validation_groups']<2:
        return None,dict(info,status='INSUFFICIENT_DATA')
    def arrays(rr):
        return (np.array([r['alternative'] for r in rr],dtype=float),np.array([r['baseline'] for r in rr],dtype=float),
                np.array([r['delta'] for r in rr],dtype=float),np.array([1. if r['incumbent']==incumbent_sha else .25 for r in rr]))
    a,b,y,w=arrays(tr);av,bv,yv,wv=arrays(va)
    need(a.shape==b.shape and a.shape[1]==av.shape[1] and np.isfinite(a).all() and np.isfinite(b).all(),'training features')
    mean=np.concatenate((a,b)).mean(0);scale=np.maximum(np.concatenate((a,b)).std(0),.05)
    norm=lambda x:np.clip((x-mean)/scale,-8,8)
    a,b,av,bv=map(norm,(a,b,av,bv));rng=np.random.default_rng(20261227+generation)
    w1=rng.normal(0,1/np.sqrt(a.shape[1]),(a.shape[1],32));b1=np.zeros(32);w2=rng.normal(0,.01,(32,3))
    def loss(a,b,y,w):
        d=(np.tanh(a@w1+b1)-np.tanh(b@w1+b1))@w2-y
        return float(np.sum(w[:,None]*d*d)/(3*w.sum()))
    zero=float(np.sum(wv[:,None]*yv*yv)/(3*wv.sum()))
    best=None;bestloss=float('inf')
    for ep in range(80):
        for idx in np.array_split(rng.permutation(len(a)),max(1,(len(a)+63)//64)):
            aa,bb,yy,ww=a[idx],b[idx],y[idx],w[idx]
            ha=np.tanh(aa@w1+b1);hb=np.tanh(bb@w1+b1)
            e=2*((ha-hb)@w2-yy)*ww[:,None]/(3*ww.sum())
            g2=(ha-hb).T@e+.0001*w2
            ea=(e@w2.T)*(1-ha*ha);eb=-(e@w2.T)*(1-hb*hb)
            g1=aa.T@ea+bb.T@eb+.0001*w1;gb=(ea+eb).sum(0)
            for p,g in ((w1,g1),(b1,gb),(w2,g2)):p-=.015*np.clip(g,-2,2)
        vl=loss(av,bv,yv,wv)
        if vl<bestloss:bestloss=vl;best=(w1.copy(),b1.copy(),w2.copy(),ep)
    if best is None:return None,dict(info,status='NONFINITE_FIT')
    info.update(validation_mse=bestloss,zero_mse=zero,best_epoch=best[3],status='FIT')
    if bestloss>=zero:return None,dict(info,status='NO_VALIDATION_GAIN')
    return dict(schema=SCHEMA,kind='mlp',generation=generation,mean=mean.tolist(),scale=scale.tolist(),
                w1=best[0].tolist(),b1=best[1].tolist(),w2=best[2].tolist()),info
def database(path):
    c=sqlite3.connect(path)
    c.execute('PRAGMA journal_mode=WAL')
    c.executescript('''CREATE TABLE IF NOT EXISTS generations(id INTEGER PRIMARY KEY AUTOINCREMENT,run TEXT NOT NULL UNIQUE,status TEXT NOT NULL,report TEXT);
    CREATE TABLE IF NOT EXISTS battles(id TEXT PRIMARY KEY,generation INTEGER NOT NULL,phase TEXT NOT NULL,receipt TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS pairs(id TEXT PRIMARY KEY,generation INTEGER NOT NULL,group_id TEXT NOT NULL,data TEXT NOT NULL);''')
    return c
def append_pair(c,g,r):
    c.execute('INSERT OR IGNORE INTO pairs VALUES(?,?,?,?)',(r['id'],g,r['group'],encoded(r).decode()))
    saved=c.execute('SELECT data FROM pairs WHERE id=?',(r['id'],)).fetchone()[0]
    need(json.loads(saved)==r,'pair id collision')
def load_pairs(c):return [json.loads(x[0]) for x in c.execute('SELECT data FROM pairs ORDER BY id')]
