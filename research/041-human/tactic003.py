#!/usr/bin/env python3
"""TACTIC003 overnight: targeted rollouts, Qwen rules, cumulative models and ablation."""
import argparse, collections, concurrent.futures, hashlib, json, os, random, shutil, subprocess, sys, time, urllib.request
from pathlib import Path
import numpy as np
import tactic002 as T

HERE=Path(__file__).resolve().parent
OLD_RUN='20261225-215545-323811'
OLD_BASE=dict(T.BASE)
BASE={'A':'ee051c3daebcdabcc7b540d682144d9f466334999ea1f660eacadd1550c846f1',
      'B':'d566d42c45f0e55c05ce89814dfb33941abb4bbc1ca1f091c639200728ad6d1e'}
EXPERIENCE={'A':'0fd843b77168d3dcfc2e19df4b7a08203617c239bef1cd874ea411a1d7af8f9d',
            'B':'14d635fb572d280b8185a0252b10475db1e3dfd11e1bbc0b76460e7a0c5833b4'}
STRATA=('tempo','exposure','combo','support')
TEAMS=T.TEAMS
QUOTA={'train':72,'test':24} # per team; 192 roots, 6144 branches maximum
MIN_TRAIN=24
PORT=8097
need,sha,load,save=T.need,T.sha,T.load,T.save

def configure(series):
    need(1<=series<=50,'series range')
    offset=(series-1)*1000
    T.BASE=dict(BASE)
    T.SOURCE_SEEDS=tuple(range(2300501+offset,2300629+offset))
    T.CONT_SEEDS=tuple(range(940101+offset,940105+offset))
    T.EXAM_FIRST=2400501+offset
    T.EXAM_SEEDS=tuple(range(T.EXAM_FIRST,T.EXAM_FIRST+16))
    T.WORKER=HERE/'tactic003_worker.py'
    T.group=lambda seed:hashlib.sha256(f'TACTIC003-source:{seed}'.encode()).hexdigest()
    return tuple(range(2500501+offset,2500517+offset))

def inputs(a,C):
    state=C.W.state_dir(a.root)
    oldrun=a.root/'data/factions/castle/tactic002'/OLD_RUN
    prior=load(oldrun/'report.json')
    need(sha(oldrun/'report.json')=='574acbf5957dfa688972bbb689842982c4e5f19790808710d3eed7c2bbbc68c5' and prior['status']=='TACTIC002_COMPLETE','TACTIC002 result pin')
    need(sha(oldrun/'positions.json')=='fc025eaabaa12778920c4c284e34cff29a5cd5a3cc2e4e7315c448ffb0583c08','old root pin')
    old={};models={};meta={}
    for t in TEAMS:
        paths=sorted(state.glob(f'*/G{T.GEN[t]:04d}/{t}/experience.npz'))
        need(paths and len({sha(p) for p in paths})==1,'historical corpus '+t)
        p=paths[0];receipt=load(p.parent/'training.json')
        need(receipt['corpus_sha256']==sha(p) and receipt['model_sha256']==OLD_BASE[t],'historical provenance '+t)
        prev=oldrun/'candidate'/t/'weights.json'
        exp=oldrun/'candidate'/t/'new-experience.npz'
        need(sha(prev)==BASE[t] and sha(exp)==EXPERIENCE[t],'TACTIC002 input identity '+t)
        d=a.out/'reference'/t;d.mkdir(parents=True)
        dst=d/'weights.json';shutil.copy2(prev,dst)
        need(sha(dst)==BASE[t],'frozen copy '+t)
        models[t]=str(dst)
        def arrays(path):
            with np.load(path,allow_pickle=False) as z:return z['x'],z['y'],z['groups']
        x,y,g=arrays(p);nx,ny,ng=arrays(exp)
        need(x.ndim==2 and nx.ndim==2 and x.shape[1]==nx.shape[1]==901 and y.shape==(len(x),10) and ny.shape==(len(nx),10) and len(g)==len(x) and len(ng)==len(nx) and len(nx)==128,'corpus schema')
        need(all(np.isfinite(v).all() for v in (x,y,nx,ny)),'finite corpus')
        # Preserve the successful TACTIC002 weighting; repeated rows are weights, not new examples.
        old[t]=(np.concatenate((x,np.tile(nx,(8,1)))),np.concatenate((y,np.tile(ny,(8,1)))),np.concatenate((g,np.tile(ng,8))))
        meta[t]=dict(model=str(prev),model_sha256=sha(prev),historical_corpus=str(p),historical_sha256=sha(p),
                     prior_experience=str(exp),prior_sha256=sha(exp),historical_examples=len(x),prior_unique_examples=len(nx),prior_weight=8)
    save(a.out/'inputs.json',meta)
    return models,old,meta,load(oldrun/'positions.json')

def root_score(row,index,stratum):
    f=np.asarray(row['tactical']);k=np.asarray([row['action_types'][str(i)] for i in row['legal_ids']])
    col=lambda name:f[:,index[name]]
    attack=k==3;move=k==2;wait=k==0
    threat=col('melee_threat_value')+col('shoot_threat_value')
    base=row['legal_ids'].index(row['chosen'])
    combo=(1-col('cheap_attacker_ratio'))*col('target_value')*col('potential_followup_allies')*(.5+col('followup_acts_after_actor'))
    if stratum=='tempo':
        return float(4*bool(wait.any())+3*(row['round']<=2)+2*col('wait_tempo').max()+threat[base])
    if stratum=='exposure':
        return float(3*bool((attack|move).any())+3*threat[base]+threat.max()-threat.min()+(row['round']<=2))
    if stratum=='combo':return float(3*bool(attack.any())+8*combo[attack].max()) if attack.any() else -1.
    return float(3*bool(move.any())+col('near_ally_value').max()+3*col('shooter_cover_gain').max())

def menu(row,index,stratum,seed):
    ids=row['legal_ids'];f=np.asarray(row['tactical']);z=np.asarray(row['forecast'])
    kinds=[row['action_types'][str(i)] for i in ids];base=ids.index(row['chosen']);selected=[base]
    col=lambda name:f[:,index[name]]
    threat=col('melee_threat_value')+col('shoot_threat_value')
    def take(kind,score):
        pool=[i for i in range(len(ids)) if i not in selected and kind(i)]
        if pool and len(selected)<3:selected.append(max(pool,key=lambda i:(float(score[i]),float(z[i,8]),-float(z[i,9]),-ids[i])))
    if stratum in ('tempo','exposure'):
        take(lambda i:kinds[i]==0,col('wait_tempo'))
        take(lambda i:kinds[i]==2,col('near_ally_value')+col('shooter_cover_gain')-2*threat)
    elif stratum=='combo':
        take(lambda i:kinds[i]==3,(1-col('cheap_attacker_ratio'))*col('target_value')*col('potential_followup_allies')*(.5+col('followup_acts_after_actor')))
        take(lambda i:kinds[i]==0 or kinds[i]==2,col('wait_tempo')+col('near_ally_value')-threat)
    else:
        take(lambda i:kinds[i]==2,col('near_ally_value')+2*col('shooter_cover_gain')-2*threat)
        take(lambda i:kinds[i]==0,col('wait_tempo'))
    while len(selected)<3:
        unused=[i for i in range(len(ids)) if i not in selected and kinds[i] not in {kinds[j] for j in selected}]
        pool=unused or [i for i in range(len(ids)) if i not in selected]
        selected.append(max(pool,key=lambda i:(float(z[i,8]),-float(z[i,9]),-ids[i])))
    rng=random.Random(seed*1009+row['turn']*17+row['side'])
    selected.append(rng.choice([i for i in range(len(ids)) if i not in selected]))
    return [ids[i] for i in selected]

def select_positions(a,C,models,old,prior):
    from castle_tactics007 import INDEX
    from castle_context011 import decode_board
    seen={str(x) for t in TEAMS for x in old[t][2]}
    seen.update(p['root'] for p in prior)
    # Previously reserved QWEN050 test states must not become training states.
    history=C.history(a.root/'data/factions/castle/qwen050')
    seen.update(history['train']['roots']);seen.update(history['test']['roots'])
    counts=collections.Counter();chosen=[];sources=[]
    for seed in T.SOURCE_SEEDS:
        case=a.out/'battles'/f'source-{seed}'
        policy=TEAMS if (seed-T.SOURCE_SEEDS[0])%2==0 else TEAMS[::-1]
        rows,z=T.terminal(C,case,seed,BASE,policy)
        split='test' if (seed-T.SOURCE_SEEDS[0])%8 in (3,6) else 'train'
        sources.append(dict(seed=seed,split=split,status='CAP' if z is None else 'COMPLETE',decisions=len(rows)))
        if z is None:continue
        for side,team in enumerate(policy):
            if counts[split,team]>=QUOTA[split]:continue
            st=STRATA[((seed-T.SOURCE_SEEDS[0])//4+side+(seed-T.SOURCE_SEEDS[0])%4)%4]
            pool=[r for r in rows if r['side']==side and len(r['legal_ids'])>=4 and r['canonical_sha256'] not in seen and not r['inactivity_guard']]
            if not pool:continue
            # Only pre-action information ranks positions. Terminal result used solely to reject caps.
            def priority(r):
                base=root_score(r,INDEX,st)
                speed=0.
                if st in ('tempo','exposure','support'):
                    try:
                        _,alias=decode_board(load(case/'battle'/f'board-{r["turn"]:04d}.json'))
                        need(alias[0]==side,'actor side')
                        speed=float(r['slots']['Speed'][side][alias[1]] or 0)
                    except (OSError,ValueError,TypeError,KeyError,IndexError):
                        pass
                return base+speed/18,-r['turn']
            r=max(pool,key=priority)
            bp=case/'battle';g=C.read_graph(bp,r)
            m=menu(r,INDEX,st,seed);x=C.T.matrix(g,r)
            need(x.shape==(len(r['legal_ids']),901),'root features')
            context,actions=C.features(g,r,r['forecast'],m)
            alias=None;alias_error=None
            try:
                _,alias=decode_board(load(bp/f'board-{r["turn"]:04d}.json'))
                need(alias[0]==side,'actor side')
                context_extra=dict(actor=list(alias),speed=r['slots']['Speed'][side][alias[1]],quantity=r['slots']['Qty'][side][alias[1]])
            except Exception as e:
                alias=None;alias_error=repr(e);context_extra={}
            chosen.append(dict(id=f'{seed}-t{r["turn"]}',seed=seed,turn=r['turn'],side=side,team=team,
                policies=list(policy),models=models,model_sha256=BASE,battle=str(bp),root=r['canonical_sha256'],
                baseline=r['chosen'],alternatives=m[1:],menu=m,split=split,stratum=st,group=T.group(seed),
                context=context,actions=actions,actor_alias=None if alias is None else list(alias),
                actor_context=context_extra,actor_alias_error=alias_error,
                action_types={str(i):r['action_types'][str(i)] for i in m},x=[x[r['legal_ids'].index(i)].tolist() for i in m]))
            seen.add(r['canonical_sha256']);counts[split,team]+=1
    save(a.out/'source-summary.json',sources)
    # Sort by split, then seed, keeping paired sides together.
    chosen.sort(key=lambda p:(p['split']!='train',p['seed'],p['side']))
    save(a.out/'positions.json',chosen)
    need(all(counts['train',t]>=MIN_TRAIN and counts['test',t]>=10 for t in TEAMS),'insufficient fresh roots '+str(counts))
    print('TACTIC003_ROOTS',dict((s+'-'+t,n) for (s,t),n in counts.items()),flush=True)
    return chosen

def actor_metric(C,case,p):
    # Quantity survival before next observed activation of the same stack.
    # No HP inference, no claim of an exact moment of death when unobserved.
    alias=p['actor_alias']
    if alias is None:return {'status':'UNAVAILABLE_SOURCE_ALIAS'}
    try:
        bp=case/'battle'
        rows=C.rows_of(bp)
        aliases=[json.loads(l) for l in (bp/'actor-alias.jsonl').read_text().splitlines()]
        need(len(aliases)==len(rows) and all(v['turn']==i+1 for i,v in enumerate(aliases)),'alias journal coverage')
        n=p['turn']-1;need(aliases[n].get('actor')==alias,'root actor alias')
        side,slot=alias;start=int(rows[n]['slots']['Qty'][side][slot] or 0)
        need(start>0,'actor quantity')
        for i in range(n+1,len(rows)):
            v=aliases[i]
            if 'error' in v:return {'status':'UNAVAILABLE_ALIAS','turn':i+1}
            q=int(rows[i]['slots']['Qty'][side][slot] or 0)
            if q==0 or v.get('actor')==alias:
                return dict(status='DESTROYED' if q==0 else 'NEXT_ACTIVATION',start_qty=start,qty=q,
                            quantity_loss_fraction=(start-q)/start,decisions_until=i-n)
        res=load(bp/'result.json') if (bp/'result.json').is_file() else {}
        if res.get('winner')==1-side:
            return dict(status='DESTROYED_BY_TERMINAL',start_qty=start,qty=0,quantity_loss_fraction=1.)
        return {'status':'NO_NEXT_ACTIVATION_OBSERVED','start_qty':start}
    except Exception as e:return {'status':'UNAVAILABLE','error':repr(e)}

def audit_block(a,C,V,pp,script):
    result=[]
    for p in pp:
        b=T.audit_root(a,C,V,p,script)
        b.update(split=p['split'],stratum=p['stratum'])
        for r in b['rows']:r['actor_metric']=actor_metric(C,a.out/'battles'/r['case'],p)
        result.append(b)
    return result

def metrics(block,action):
    rr=[r for r in block['rows'] if r['action']==action]
    need(len(rr)==8 and all(r['status']=='COMPLETE' for r in rr),'paired complete actions')
    actor=[r['actor_metric']['quantity_loss_fraction'] for r in rr if 'quantity_loss_fraction' in r['actor_metric']]
    return dict(enemy=float(np.mean([r['loss'][1] for r in rr])),own=float(np.mean([r['loss'][0] for r in rr])),
                actor_quantity_loss=None if len(actor)!=len(rr) else float(np.mean(actor)),
                actor_metric_coverage=len(actor))

def lessons(pp,table,limit=28):
    by={p['id']:p for p in pp if p['split']=='train'};out=[]
    for block in table:
        p=by.get(block['id'])
        if p is None or block['status']!='COMPLETE':continue
        base=metrics(block,p['baseline'])
        for aid in p['alternatives']:
            m=metrics(block,aid)
            out.append(dict(id=p['id'],stratum=p['stratum'],context=p['context'],actor=p['actor_context'],
                baseline=p['actions'][str(p['baseline'])],alternative=p['actions'][str(aid)],
                baseline_measured=base,alternative_measured=m,enemy_gain=m['enemy']-base['enemy'],own_change=m['own']-base['own']))
    # Balance positive/negative, and round-robin tactical categories.
    selected=[]
    for sign in (1,-1):
        for st in STRATA:
            pool=[v for v in out if v['stratum']==st and (v['enemy_gain']>0)==(sign==1)]
            pool.sort(key=lambda v:(-sign*v['enemy_gain'],v['own_change'],v['id']))
            selected.extend(pool[:max(1,limit//8)])
    return selected[:limit]

class Qwen:
    def __init__(self,a,cpus):
        self.a=a;self.cpus=cpus;self.proc=None;self.error=None;self.log=None
        self.url=f'http://127.0.0.1:{PORT}'
        self.opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    def http(self,path,body=None,timeout=10):
        data=None if body is None else json.dumps(body,ensure_ascii=False,allow_nan=False).encode()
        with self.opener.open(urllib.request.Request(self.url+path,data=data,headers={'Content-Type':'application/json'}),timeout=timeout) as f:return json.loads(f.read())
    def start(self):
        import socket
        with socket.socket() as sock:
            need(sock.connect_ex(('127.0.0.1',PORT))!=0,'dedicated Qwen port already in use')
        model=self.a.qwen_model
        need(model.is_file() and Path(str(model).replace('00001-of-00002','00002-of-00002')).is_file(),'local two-part Qwen4 model missing; do not download')
        need(self.a.llama_server.is_file() and shutil.which('taskset'),'llama-server/taskset missing')
        available=int(next(x.split()[1] for x in Path('/proc/meminfo').read_text().splitlines() if x.startswith('MemAvailable:')))
        need(available>=48*1024**2,'Qwen startup needs 48 GiB available RAM')
        self.log=(self.a.out/'qwen-server.log').open('wb')
        args=['taskset','-c',','.join(map(str,self.cpus)),str(self.a.llama_server),'-m',str(model),'-ngl','0','-t','4','-tb','4',
              '-c','32768','-np','1','--no-context-shift','--jinja','--host','127.0.0.1','--port',str(PORT),'--alias','castle-qwen']
        self.proc=subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=self.log,stderr=subprocess.STDOUT)
        save(self.a.out/'qwen-launch.json',dict(pid=self.proc.pid,args=args))
        until=time.monotonic()+240
        while time.monotonic()<until:
            need(self.proc.poll() is None,'Qwen server exited')
            try:
                if self.http('/health').get('status')=='ok':return
            except Exception:pass
            time.sleep(2)
        raise TimeoutError('Qwen startup timeout')
    def ask(self,R,tag,payload):
        begin=time.monotonic();record={'tag':tag,'request':payload};result=[]
        try:
            if self.proc is None:self.start()
            need(self.proc.poll() is None,'Qwen unavailable')
            body={'model':'castle-qwen','stream':False,'messages':[
                {'role':'system','content':R.SYSTEM+' Use the human examples as hypotheses, not labels. Prioritize tempo, delayed exposure, cheap retaliation removal and coordination. Do not invent unavailable features or infer future randomness.'},
                {'role':'user','content':json.dumps(payload,ensure_ascii=False,separators=(',',':'),allow_nan=False)}],
                'response_format':{'type':'json_schema','json_schema':{'name':'rules','strict':True,'schema':R.schema()}},
                'chat_template_kwargs':{'enable_thinking':False},'temperature':.2,'max_tokens':3500}
            reply=self.http('/v1/chat/completions',body,timeout=900)
            record['response']=reply
            c=reply['choices'][0]
            need(c['finish_reason']=='stop','Qwen truncated')
            ans=json.loads(c['message']['content'])
            need(isinstance(ans,dict) and set(ans)=={'rules'} and 1<=len(ans['rules'])<=6,'Qwen answer schema')
            for rule in ans['rules']:
                try:result.append(R.validate(rule))
                except Exception as e:record.setdefault('rejected',[]).append(repr(e))
            need(result,'no valid rules')
            record['status']='OK'
        except Exception as e:
            record.update(status='FAILED',error=repr(e))
        record.update(seconds=time.monotonic()-begin,rules=result)
        save(self.a.out/f'qwen-{tag}.json',record)
        print('QWEN',tag,record['status'],len(result),'rules',flush=True)
        return result
    def close(self):
        if self.proc is not None and self.proc.poll() is None:
            self.proc.terminate()
            try:self.proc.wait(timeout=15)
            except subprocess.TimeoutExpired:self.proc.kill();self.proc.wait()
        if self.log:self.log.close()

def judge(C,R,rule,pp,table,split):
    by={p['id']:p for p in pp if p['split']==split};en=collections.defaultdict(list);own=collections.defaultdict(list)
    changed=set();applied=0;changes=0;all_equal=True
    for b in table:
        p=by.get(b['id'])
        if p is None or b['status']!='COMPLETE':continue
        aid=R.apply(rule,p['context'],p['actions'],p['menu'])
        if aid is None:continue
        applied+=1
        a,m=metrics(b,p['baseline']),metrics(b,aid)
        d=m['enemy']-a['enemy'];o=m['own']-a['own']
        en[p['seed']].append(d);own[p['seed']].append(o)
        # Equality for every matched rollout, not just equal averages.
        lookup={(r['seed'],r['policy'],r['action']):r for r in b['rows']}
        all_equal=all_equal and all(abs(lookup[s,k,aid]['loss'][1]-lookup[s,k,p['baseline']]['loss'][1])<1e-9 for s in T.CONT_SEEDS for k in T.POLICIES)
        if aid!=p['baseline']:changes+=1;changed.add(p['seed'])
    out=dict(split=split,applied=applied,changed=changes,changed_battles=len(changed),verdict='INCONCLUSIVE')
    if en:
        e,ec=C.interval(en);o,oc=C.interval(own)
        out.update(enemy_gain=e,enemy_ci95=ec,own_change=o,own_ci95=oc)
        if len(changed)>=10 and applied>=10 and changes>=5:
            if ec[0]>0 or (all_equal and oc[1]<0):out['verdict']='BETTER'
            elif ec[1]<0 or (all_equal and oc[0]>0):out['verdict']='WORSE'
    return out

def train(a,C,old,pp,table,report):
    by={p['id']:p for p in pp if p['split']=='train'}
    samples=[];report['training']={}
    for i,t in enumerate(TEAMS):
        xx=[];yy=[];gg=[]
        for b in table:
            p=by.get(b['id'])
            if p is None or p['team']!=t or b['status']!='COMPLETE':continue
            for k,aid in enumerate(p['menu']):
                rr=[r for r in b['rows'] if r['action']==aid]
                need(len(rr)==8 and {(r['seed'],r['policy']) for r in rr}==set((s,k) for s in T.CONT_SEEDS for k in T.POLICIES),'train paired coverage')
                y=np.mean([r['y'] for r in rr],axis=0,dtype=np.float64).astype(np.float32)
                xx.append(p['x'][k]);yy.append(y);gg.append(p['group'])
                samples.append(dict(id=p['id'],team=t,action=aid,group=p['group'],target=y.tolist()))
        x=np.asarray(xx,np.float32);y=np.asarray(yy,np.float32);g=np.asarray(gg)
        need(len(x)>=4*MIN_TRAIN and len(set(g.tolist()))>=MIN_TRAIN,'complete training root minimum '+t)
        ox,oy,og=old[t]
        init=C.T.load(a.out/'reference'/t/'weights.json')
        for name,arrays in [('ablation',(ox,oy,og)),('candidate',(np.concatenate((ox,np.tile(x,(8,1)))),np.concatenate((oy,np.tile(y,(8,1)))),np.concatenate((og,np.tile(g,8)))))]:
            # Same initial weights, epochs, learning rate and RNG seed; corpus alone differs.
            model=C.W.train_from(*arrays,603003+100000*i,init,epochs=6,lr=.0004)
            d=a.out/name/t;d.mkdir(parents=True);w=d/'weights.json'
            C.T.save(w,model)
            need(np.array_equal(C.T.forecasts(x,model),C.T.forecasts(x,C.T.load(w))),'checkpoint roundtrip')
            report['training'][name+'/'+t]=dict(model_sha256=sha(w),examples=len(arrays[0]),new_unique=0 if name=='ablation' else len(x),epochs=6,lr=.0004)
        np.savez_compressed(a.out/'candidate'/t/'new-experience.npz',x=x,y=y,groups=g)
        print('TACTIC003_TRAINED',t,len(x),'unique measured examples',flush=True)
        save(a.out/'report.json',report)
    save(a.out/'new-samples.json',samples)

def exam_all(a,C,exam,report):
    C.W.out_dir=lambda root:a.out
    C.W.FROZEN_G0006=dict(BASE)
    original=C.W.find_by_sha
    refs={v:a.out/'reference'/t/'weights.json' for t,v in BASE.items()}
    C.W.find_by_sha=lambda state,h:refs[h] if h in refs else original(state,h)
    exam.SEEDS={'holdout':T.EXAM_FIRST}
    sys.argv=['exam.py','--root',str(a.root),'--run','tactic003','--set','holdout','--seeds','16','--workers',str(a.workers)]
    for name in ('reference','ablation','candidate'):sys.argv+=['--candidate',name+'=dir:'+str(a.out/name)]
    need(exam.main()==0,'exam incomplete')
    path=a.out/'holdout-tactic003/report.json';z=load(path)
    need(z['seeds']==list(T.EXAM_SEEDS) and z['reference']=='reference' and len(z['battles'])==576,'exam coverage')
    for t in TEAMS:
        need(z['weights_sha256']['reference/'+t]==BASE[t],'exam baseline identity')
        for name in ('ablation','candidate'):need(z['weights_sha256'][name+'/'+t]==report['training'][name+'/'+t]['model_sha256'],'exam candidate identity')
    report['exam']=dict(sha256=sha(path),vs_reference=z['primary_comparisons'],
                         vs_ablation=[v for v in exam.paired_strength(z['battles'],'ablation',exam.interval)['primary_comparisons'] if v['candidate']=='candidate'],
                         caps=sum(v['status']!='COMPLETE' for v in z['battles']))

def full_rule(a,C,E,rule,seeds,models):
    import confirm
    target=a.out/'rule-confirm';target.mkdir();save(target/'rule.json',rule)
    engine=E.Engine(a.root,target,a.workers)
    try:
        jobs=confirm.jobs_for(target/'rule.json',models,seeds)
        need(len(jobs)==128,'rule trial coverage')
        cost=engine.run(jobs)
        # Validate result identity and receipts before the reviewer summarizer.
        for j in jobs:
            case=target/'battles'/j['id'];need(load(case/'lifecycle.json')['job']==C.digest_json(j),'rule job identity')
            z=load(case/'battle/result.json');args=j['args']
            specs=[args[args.index('--left')+1],args[args.index('--right')+1]]
            need(z['players']==specs and z['seed']==int(args[args.index('--seed')+1]) and z['model_sha256']=={str(i):sha(Path(s[6:])) for i,s in enumerate(specs)},'rule result identity')
        result=confirm.summarize(target/'battles',seeds)
        result.update(cost=cost,scope='fresh full battles; reviewer live menu differs from four-action training menu')
        save(target/'report.json',result)
        return result
    finally:
        for lock in engine.locks:lock.close()

def main():
    p=argparse.ArgumentParser()
    for k in ('root','review','lab','gate','out','qwen-model','llama-server'):p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--hours',type=float,default=8);p.add_argument('--series',type=int,default=1)
    a=p.parse_args()
    need(3<=a.hours<=12,'hours 3..12')
    cpus=sorted(os.sched_getaffinity(0));need(len(cpus)>=12,'need 12 permitted logical CPUs (8 VCMI + 4 Qwen)')
    a.workers=8
    rule_seeds=configure(a.series)
    # Import NumPy with BLAS threads already limited by launcher, then pin VCMI
    # children to eight CPUs; Qwen taskset has the other four.
    os.sched_setaffinity(0,set(cpus[:8]))
    C,V,E,exam=T.setup(a)
    import rules as R
    a.out.mkdir(parents=True,exist_ok=False)
    report=dict(status='FAILED_OR_INTERRUPTED',stage='preflight',series=a.series,planned_source=128,planned_roots=192,planned_branches=6144,
                planned_exam=576,optional_rule_battles=128,source_seeds=T.SOURCE_SEEDS,continuation_seeds=T.CONT_SEEDS,exam_seeds=T.EXAM_SEEDS,
                rule_seeds=rule_seeds,cpus={'vcmi':cpus[:8],'qwen':cpus[8:12]},promotion=False,
                scope='one fixed Castle mirror; human observations are hypotheses, not replay labels')
    started=time.monotonic();eng=None;pool=None;q=None;future=None
    def checkpoint(stage):report['stage']=stage;save(a.out/'report.json',report)
    checkpoint('preflight')
    try:
        T.resource(a)
        script=a.review/'research/035-castle/castle_dual011.py'
        T.tactic002_worker.source(script)
        # Compile exact supplemental worker transformation without importing Gym.
        import tactic003_worker
        tactic003_worker.source(script)
        need(sha(a.gate)==T.GATE_SHA,'approved reseed report')
        eng=E.Engine(a.root,a.out,a.workers,a.lab);V.approved(a.gate,eng)
        report['engine']=eng.identity()
        models,old,meta,prior=inputs(a,C)
        # Never silently reuse a source or exam seed block from a prior night.
        wanted=set(T.SOURCE_SEEDS+T.EXAM_SEEDS+rule_seeds)
        store=a.out.parent
        for f in store.glob('*/report.json'):
            if f.parent==a.out:continue
            prev=load(f)
            used=set(prev.get('source_seeds',[])+prev.get('exam_seeds',[])+prev.get('rule_seeds',[]))
            need(not wanted&used,'series already used; choose a fresh --series')
        human=load(HERE/'TACTIC003-human-episodes.json')
        note=(HERE/'TACTIC002-HUMAN-01.md').read_text().split('## Next experiment proposal')[0]
        save(a.out/'human-episodes.json',human)
        (a.out/'human-notes.md').write_text(note)
        prompt=dict(features=list(C.ACTION_FEATURES),context_features=list(C.CONTEXT_FEATURES),human_battle=human,observations=note)
        # First Qwen request overlaps the source and development rollouts.
        q=Qwen(a,cpus[8:12]);pool=concurrent.futures.ThreadPoolExecutor(max_workers=1)
        future=pool.submit(q.ask,R,'human',prompt)
        checkpoint('source_battles')
        jobs=[T.base_job(s,models,script) for s in T.SOURCE_SEEDS]
        save(a.out/'source-plan.json',jobs)
        report['source_cost']=eng.run(jobs)
        pp=select_positions(a,C,models,old,prior)
        alljobs=[T.job_for(V,p,act,s,k,script) for p in pp for act in p['menu'] for s in T.CONT_SEEDS for k in T.POLICIES]
        need(len(alljobs)==len({j['id'] for j in alljobs})==32*len(pp),'unique branch plan')
        save(a.out/'branch-plan.json',alljobs)
        report.update(selected_roots=len(pp),selected_branches=len(alljobs),branch_costs=[])
        table=[];initial=[];refine=None;dev_complete=False
        for split in ('train','test'):
            batch_roots=[p for p in pp if p['split']==split]
            checkpoint('branches_'+split)
            for off in range(0,len(batch_roots),4):
                T.resource(a)
                if time.monotonic()-started>=(a.hours-1)*3600:
                    report['time_budget_reached']=True;break
                block=batch_roots[off:off+4]
                batch=[T.job_for(V,p,act,s,k,script) for p in block for act in p['menu'] for s in T.CONT_SEEDS for k in T.POLICIES]
                report['branch_costs'].append(eng.run(batch))
                table.extend(audit_block(a,C,V,block,script))
                save(a.out/'outcomes.json',table)
                report.update(branch_done=sum(len(p['rows']) for p in table),branch_caps=sum(r['status']=='CAP' for p in table for r in p['rows']))
                checkpoint('branches_'+split)
                print('TACTIC003_PROGRESS',report['branch_done'],'/',len(alljobs),'elapsed_min',round((time.monotonic()-started)/60,1),
                      'ETA_branch_min',round(sum(z.get('wall_seconds',0) for z in report['branch_costs'])/report['branch_done']*(len(alljobs)-report['branch_done'])/60,1),
                      'disk_GiB',round(shutil.disk_usage(a.out).free/1024**3,1),flush=True)
            if split=='train':
                initial=future.result()
                memory=[dict(rule=r,result=judge(C,R,r,pp,table,'train')) for r in initial]
                save(a.out/'qwen-memory-initial.json',memory)
                # Refine from train outcomes ONLY. This request overlaps test rollouts.
                refine=pool.submit(q.ask,R,'measured',dict(prompt,memory=memory,examples=lessons(pp,table)))
                dev_complete=len([b for b in table if b['split']=='train'])==len(batch_roots)
        report['complete_roots']={s+'-'+t:sum(b['split']==s and b['team']==t and b['status']=='COMPLETE' for b in table) for s in ('train','test') for t in TEAMS}
        more=refine.result() if refine else []
        # Freeze selected rule from TRAIN before checking TEST. Test never enters Qwen memory.
        rules={R.rule_id(r):r for r in initial+more}
        evaluated=[dict(rule_id=k,rule=r,train=judge(C,R,r,pp,table,'train')) for k,r in rules.items()]
        save(a.out/'qwen-rules-train.json',evaluated)
        save(a.out/'qwen-memory-train.json',evaluated)
        passed=[r for r in evaluated if r['train']['verdict']=='BETTER']
        chosen=max(passed,key=lambda r:(r['train']['enemy_gain'],-r['train']['own_change'],r['rule_id'])) if passed else None
        save(a.out/'qwen-frozen-selection.json',chosen)
        if chosen is not None:
            chosen=dict(chosen,test=judge(C,R,chosen['rule'],pp,table,'test'))
        save(a.out/'qwen-heldout.json',chosen)
        report['qwen']=dict(valid_rules=len(rules),train_pass=len(passed),selected=chosen,requests=[load(a.out/f'qwen-{tag}.json')['status'] for tag in ('human','measured')])
        q.close();pool.shutdown(wait=True);pool=None
        need(eng.identity()==report['engine'],'engine changed during collection')
        for lock in eng.locks:lock.close()
        eng=None
        checkpoint('train')
        train(a,C,old,pp,table,report)
        for t in TEAMS:
            need(sha(meta[t]['model'])==BASE[t] and sha(meta[t]['historical_corpus'])==meta[t]['historical_sha256'] and sha(meta[t]['prior_experience'])==meta[t]['prior_sha256'],'old input changed')
        checkpoint('exam')
        T.resource(a);exam_all(a,C,exam,report)
        checkpoint('rule_confirm')
        if chosen is not None and chosen['test']['verdict']=='BETTER' and time.monotonic()-started<(a.hours-.25)*3600:
            try:
                T.resource(a);report['rule_confirmation']=full_rule(a,C,E,chosen['rule'],rule_seeds,models)
            except Exception as e:
                report['rule_confirmation']={'status':'FAILED','error':repr(e)}
                print('TACTIC003_RULE_CONFIRM_FAILED',repr(e),flush=True)
        else:report['rule_confirmation']={'status':'NOT_RUN','reason':'no held-out BETTER rule or time reserve'}
        report.update(status='TACTIC003_COMPLETE' if len(table)==len(pp) else 'TACTIC003_BUDGET_LIMIT_COMPLETE',
                      stage='complete',all_development_roots=dev_complete)
    except BaseException as e:report['error']=repr(e);raise
    finally:
        if q:q.close()
        if pool:pool.shutdown(wait=True,cancel_futures=True)
        if q:q.close()
        if eng:
            for lock in eng.locks:lock.close()
        report['wall_seconds']=time.monotonic()-started
        save(a.out/'report.json',report)
        print('TACTIC003_SUMMARY',a.out/'report.json',report['status'],flush=True)
if __name__=='__main__':main()
