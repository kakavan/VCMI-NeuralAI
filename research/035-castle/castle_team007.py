"""Castle-only neural specialists; NumPy inference and training use identical features."""
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np

ROLES=('MOVE','ATTACK','DEFENSE','TEAM')
STATS=(('Qty',100),('Attack',50),('Defense',50),('Shots',32),('Dmg (min)',100),('Dmg (max)',100),('HP',300),('HP left',300),('Speed',30),('Queue',30))
ABILITY=((1,0,0,0,0,0,0,0,0),(0,1,1,0,0,0,0,0,0),(0,0,0,1,1,0,0,0,0),(0,0,0,0,0,1,0,0,0),(0,1,0,0,0,0,1,0,0),(0,0,0,0,0,0,0,1,0),(0,0,0,1,0,0,0,0,1))
EPSILON=.12
SCHEMA='castle-team007-v1'
from castle_tactics007 import tactics

def require(ok,msg):
    if not ok: raise ValueError(msg)

def digest(path):
    with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def matrix(g,row):
    from action_features033 import action_features
    ids=g['active_action_ids']; kind={int(k):v for k,v in row['action_types'].items()}
    require(ids==row['legal_ids'] and ids and len(ids)==len(set(ids)) and set(kind)==set(ids),'legal IDs')
    n={k:np.asarray(v,dtype=np.float32) for k,v in g['nodes'].items()}
    require(set(n)=={'Unit','Hex','Player','Action','Global'} and n['Unit'].ndim==2 and n['Unit'].shape[1]==35 and n['Hex'].shape==(165,34) and n['Player'].shape==(2,10) and n['Global'].shape==(1,10) and n['Action'].shape[1]==7,'V15 schema')
    require(all(np.isfinite(v).all() for v in n.values()),'node finite')
    side=row['side']; require(side in (0,1),'side'); slots=row['slots']
    context=[float(side),row['round']/30,row['values'][side]/500,row['values'][1-side]/500]
    for s in (side,1-side):
        for i in range(7):
            for k,scale in STATS:
                x=slots[k][s][i]; present=type(x) is int
                context.extend((float(x)/scale if present else 0.,float(present)))
            state=slots['State'][s][i]
            require(isinstance(state,str),'state flags')
            context.extend(float(c in state) for c in 'WAR')
            context.extend(ABILITY[i])
    def edges(key):
        e=g['edges'].get(str(key),{'index':[[],[]],'attrs':[]}); a,b=e['index']; v=e['attrs']
        require(len(a)==len(b)==len(v),'edge shape');return zip(a,b,v)
    occ=np.zeros((2,165),np.float32); positions={}
    for u,h,_ in edges(('Unit','Occupies','Hex')):
        require(0<=u<len(n['Unit']) and 0<=h<165,'occupancy index')
        enemy=int(n['Unit'][u,4]);require(enemy in (0,1),'enemy flag')
        occ[enemy,h]+=n['Unit'][u,0];positions.setdefault(u,[]).append(h)
    owners={};targets={};ends={}
    for a,u,_ in edges(('Action','By','Unit')):
        if a in kind:
            require(a not in owners and 0<=u<len(n['Unit']),'action owner');owners[a]=u
    for name in ('IsMeleedBy','IsShotBy'):
        for u,a,v in edges(('Unit',name,'Action')):
            if a in kind and list(v)==[0.,1.]:
                require(a not in targets and 0<=u<len(n['Unit']),'primary target');targets[a]=u
    for a,h,_ in edges(('Action','EndsAt','Hex')):
        if a in kind:
            require(0<=h<165,'end hex');ends.setdefault(a,[]).append(h)
    def coords(hs):
        if not hs:return [0.,0.,0.]
        v=n['Hex'][hs];return [1.,float(np.argmax(v[:,:11],axis=1).mean()/10),float(np.argmax(v[:,11:26],axis=1).mean()/14)]
    def unit(u):
        return [0.]*39 if u is None else [1.]+n['Unit'][u].tolist()+coords(positions.get(u,[]))
    direct=action_features(g,kind); rows=[]
    for a,d in zip(ids,direct):
        rows.append(context+occ.ravel().tolist()+[float(kind[a]==k) for k in range(5)]+d+unit(owners.get(a))+unit(targets.get(a))+coords(ends.get(a,[])))
    x=np.asarray(rows,dtype=np.float32);require(len(x)==len(ids) and np.isfinite(x).all(),'input finite');return np.concatenate((x,tactics(g,row)),axis=1)

def labels(outcome):
    o1,e1=outcome['interval_loss_pct']['1'];o3,e3=outcome['interval_loss_pct']['3'];o5,e5=outcome['interval_loss_pct']['5'];o,e=outcome['terminal_loss_pct']
    y=np.array([e3,o3,e1,o1,o1,o5,e5-e1,o5-o1,e,o],dtype=np.float32)/100
    require(np.isfinite(y).all(),'label finite');return y

def forward(x,w):return np.maximum(x@w[0]+w[1],0)@w[2]+w[3]

def fit(x,y,seed,epochs=24):
    rng=np.random.default_rng(seed); dim=x.shape[1]; hidden=32
    w=[rng.normal(0,(2/dim)**.5,(dim,hidden)).astype(np.float32),np.zeros(hidden,np.float32),rng.normal(0,.1,(hidden,2)).astype(np.float32),np.zeros(2,np.float32)]
    m=[np.zeros_like(v) for v in w];v=[np.zeros_like(z) for z in w];t=0
    for ep in range(epochs):
        for idx in np.array_split(rng.permutation(len(x)),max(1,(len(x)+127)//128)):
            z=x[idx]; h=np.maximum(z@w[0]+w[1],0); d=2*(h@w[2]+w[3]-y[idx])/len(idx); dh=(d@w[2].T)*(h>0)
            grads=[z.T@dh,dh.sum(0),h.T@d,d.sum(0)];t+=1
            for i,g in enumerate(grads):
                g=np.clip(g,-5,5);m[i]=.9*m[i]+.1*g;v[i]=.999*v[i]+.001*g*g
                w[i]-=.002*(m[i]/(1-.9**t))/(np.sqrt(v[i]/(1-.999**t))+1e-8)
    require(all(np.isfinite(a).all() for a in w),'weights finite');return w

def forecasts(x,model):
    p=np.concatenate([forward(x,model[role]) for role in ROLES],axis=1)
    y=forward(p,model['COORDINATOR']); z=np.concatenate((p,y),axis=1)
    require(z.shape==(len(x),10) and np.isfinite(z).all(),'forecast finite');return z

def train(x,y,groups,seed):
    require(x.ndim==2 and y.shape==(len(x),10) and len(groups)==len(x) and np.isfinite(x).all() and np.isfinite(y).all(),'training shape')
    coord=np.array([int(g[:8],16)%4==0 for g in groups]);require(coord.sum()>=12 and (~coord).sum()>=24,'insufficient disjoint training groups')
    with ThreadPoolExecutor(max_workers=4) as pool:
        models=dict(zip(ROLES,pool.map(lambda i:fit(x[~coord],y[~coord,2*i:2*i+2],seed+i),range(4))))
    p=np.concatenate([forward(x[coord],models[r]) for r in ROLES],axis=1)
    models['COORDINATOR']=fit(p,y[coord,8:],seed+4)
    return models,{'expert_examples':int((~coord).sum()),'coordinator_examples':int(coord.sum()),'expert_graphs':len(set(np.asarray(groups)[~coord])),'coordinator_graphs':len(set(np.asarray(groups)[coord])),'fit_mse':np.mean((forecasts(x,models)-y)**2,axis=0).tolist()}

def save(path,models):
    with Path(path).open('x') as f:json.dump({'schema':SCHEMA,'models':{r:[v.tolist() for v in w] for r,w in models.items()}},f,allow_nan=False)

def load(path):
    data=json.loads(Path(path).read_text());require(data['schema']==SCHEMA and set(data['models'])==set(ROLES+('COORDINATOR',)),'checkpoint schema')
    m={r:[np.asarray(v,dtype=np.float32) for v in w] for r,w in data['models'].items()}
    width=m[ROLES[0]][0].shape[0]
    for r,w in m.items():require([a.shape for a in w]==[(8 if r=='COORDINATOR' else width,32),(32,),(32,2),(2,)] and all(np.isfinite(a).all() for a in w),'checkpoint shape')
    return m

def select(ids,kind,z,seed,side,step):
    require(len(ids)==len(z) and np.isfinite(z).all(),'choice schema')
    rng=np.random.default_rng(np.random.SeedSequence([seed,side,step,5005]))
    exploratory=bool(rng.random()<EPSILON)
    if exploratory:
        k=int(rng.choice(sorted(set(kind.values()))));a=int(rng.choice([a for a in ids if kind[a]==k]))
    else:
        best=float(z[:,8].max()); pool=[i for i in range(len(ids)) if best-float(z[i,8])<=.005]
        a=ids[min(pool,key=lambda i:(float(z[i,9]),ids[i]))]
    return a,exploratory
