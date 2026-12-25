#!/usr/bin/env python3
"""TACTIC001: frozen native engine, parallel paired rollouts, train and exam a candidate root ranker."""
import argparse, concurrent.futures as cf, hashlib, json, os, random, shutil, subprocess, sys, time
from pathlib import Path
for key in ('OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS'):
    os.environ[key]='1'
import numpy as np
import reseed_r1c as R
from import_human041 import atomic, encoded, need, STACK, QTY, NAMES
from prepare_roots_r1b import ROOTS, sha, load

ENGINE={'libvcmi.so':'55513e0efd944fbe789ada6eb86a8011422e2d1c7aae4f56a1670bc6ef4746ae',
        'vcmiclient':'437d2383d73c4cc489160eecb7a0c5a4667401a981e59daf00e78a5a21aeae6e',
        'vcmiserver':'efac8ae9025889ede5c0ec48baee423808c5a4c683f5894d1b0b26e1c681aced'}
PILOT_SHA='5c0c7dc4e496ff61a7058363a15805429d34db2b63134297b7ac468d3168831b'
DEV=tuple(range(920101,920109))
EXAM=tuple(range(920201,920209))
POLICIES=('margin051','greedy')
MARGIN=.025

def outcome(lines,q):
    winner,kind=map(int,lines[0].split())
    need(winner in (0,1) and kind==0,'terminal header')
    seen=set();counts=[[0]*7 for _ in range(2)]
    for line in lines[1:]:
        m=STACK.fullmatch(line);need(m is not None,'terminal stack record')
        uid,side,name,count,_=m.groups();uid,side,count=int(uid),int(side),int(count)
        need(0<=uid<14 and uid not in seen and side==uid//7 and name==NAMES[uid%7] and 0<=count<=QTY[uid%7],'terminal stack identity')
        seen.add(uid);counts[side][uid%7]=count
    need(seen==set(range(14)) and not any(counts[1-winner]) and any(counts[winner]),'terminal coverage')
    values=q['creature_values'];start=sum(x*y for x,y in zip(QTY,values))
    need(start>0 and 2*start==q['start_total'],'initial value')
    loss=[1-sum(x*y for x,y in zip(c,values))/start for c in counts]
    s=q['side'];return dict(enemy_loss=loss[1-s],own_loss=loss[s],win=int(winner==s))

def pick(ids,pred):
    best=max(float(x[0]) for x in pred)
    pool=[i for i in range(len(ids)) if best-float(pred[i,0])<=MARGIN]
    return int(ids[min(pool,key=lambda i:(float(pred[i,1]),ids[i]))])

def fit(x,y):
    # Small, deliberately experimental 901->16->2 model, no outcome or seed in input.
    x=np.asarray(x,dtype=np.float64);y=np.asarray(y,dtype=np.float64)
    need(x.ndim==2 and x.shape[1]==901 and y.shape==(len(x),2) and len(x)>1,'fit shape')
    need(np.isfinite(x).all() and np.isfinite(y).all() and ((y>=0)&(y<=1)).all(),'fit values')
    mean=x.mean(0);scale=np.maximum(x.std(0),.05)
    z=np.clip((x-mean)/scale,-5,5)
    rng=np.random.default_rng(20261225)
    w=rng.normal(0,.02,(901,16));b=np.zeros(16)
    v=rng.normal(0,.02,(16,2));c=y.mean(0)
    for _ in range(300):
        h=np.tanh(z@w+b);p=h@v+c
        d=2*(p-y)/len(x);dh=(d@v.T)*(1-h*h)
        gw=z.T@dh+.02*w;gv=h.T@d+.02*v
        w-=.01*gw;b-=.01*dh.sum(0);v-=.01*gv;c-=.01*d.sum(0)
    result={k:a.tolist() for k,a in dict(mean=mean,scale=scale,w=w,b=b,v=v,c=c).items()}
    need(np.isfinite(predict(result,x)).all(),'nonfinite model')
    return result

def predict(model,x):
    m={k:np.asarray(v,dtype=np.float64) for k,v in model.items()}
    z=np.clip((np.asarray(x)-m['mean'])/m['scale'],-5,5)
    return np.clip(np.tanh(z@m['w']+m['b'])@m['v']+m['c'],0,1)

def self_test():
    x=np.zeros((6,901));x[:,0]=np.linspace(-1,1,6)
    y=np.column_stack(((x[:,0]+1)/2,(1-x[:,0])/2))
    m=fit(x,y);p=predict(m,x)
    need(p.shape==(6,2) and np.isfinite(p).all(),'model shape')
    need(p[-1,0]>p[0,0] and p[-1,1]<p[0,1],'model did not learn synthetic ordering')
    need(m==fit(x,y),'fit repeat')
    need(pick([5,2],np.array([[.9,.8],[.89,.2]]))==2,'tie own loss')
    need(pick([5,2],np.array([[.9,.8],[.8,.2]]))==5,'primary enemy loss')
    need(not set(DEV)&set(EXAM),'seed split')
    print('TACTIC001_SELF_TEST_PASS',flush=True)

def worker(a):
    R.R.clear_env()
    for k in ('CASTLE_RESEED_REQUEST','CASTLE_RESEED','CASTLE_RESEED_TURN'):
        os.environ.pop(k,None)
    need(a.seed in DEV+EXAM and a.policy in POLICIES,'worker seed or policy')
    src,m,spec,reference,saved,row,expected=R.alternative(a)
    if a.policy=='greedy':
        R.C.choose=lambda original,row,previous,z,tactical:original(row,previous,z,tactical)
    result=R.cold(a,src,m,spec,reference,saved,row)
    q=load(a.run/'root-request.json')
    result.update(policy=a.policy,**outcome(result['terminal'],q))
    atomic(a.run/'result.json',encoded(result))

def inputs(a):
    need({k:sha(a.runtime/'bin'/k) for k in ENGINE}==ENGINE,'frozen R1C.1 engine')
    prior=a.root/'castle-checkpoint-search-r1c/20261225-202249-282380/report.json'
    need(sha(prior)==PILOT_SHA and load(prior)['status']=='R1C_NATIVE_RESEED_PILOT_PASS','R1C.1 approved pilot')
    a.approved=a.root/'castle-checkpoint-search-r1b-multi'/R.R.SESSION
    need(sha(a.approved/'report.json')==R.R.APPROVED,'approved portable histories')
    need(sha(a.roots/'report.json')==R.A.G.REPORT,'approved package report')
    need(sha(a.runtime/'weights.json')==R.S.D.MODEL_SHA,'frozen baseline weights')
    for m in load(a.roots/'report.json')['roots']:
        for k,v in m['files'].items():need(sha(a.roots/f"root-{m['root']}"/k)==v['sha256'],'root file pin')
    _,old=R.old_report(a.root)
    sys.path.insert(0,str(a.runtime/'native-docs/research/039-native'))
    import play_native039 as P
    menus={};features={}
    for root in ROOTS:
        src=a.roots/f'root-{root}'
        q=load(src/'root-request.json')
        text=(src/'root-render.txt').read_text()
        original=load(src/'root-decision.json')['chosen']
        ids=sorted({z['action'] for z in old['rows'] if z['root']==root})
        graph=json.loads(P.normalize(json.dumps(q['graph'],allow_nan=False).encode()))
        row=dict(side=q['side'],round=q['round'],values=q['values'],legal_ids=graph['active_action_ids'],
                 action_types=q['action_types'],slots={k:P.cells(text,k) for k in P.ROWS})
        need(len(ids)==3 and original in ids and set(ids)<=set(row['legal_ids']),'menu coverage')
        x=np.asarray(P.matrix(graph,row),dtype=np.float64)
        need(x.shape==(len(row['legal_ids']),901) and np.isfinite(x).all(),'feature shape')
        features[str(root)]=[x[row['legal_ids'].index(i)].tolist() for i in ids]
        menus[str(root)]=dict(ids=ids,original=original,
            random_control=random.Random(20261225+root).choice([i for i in ids if i!=original]),
            side=q['side'],request_sha256=sha(src/'root-request.json'))
    return menus,features

def train(a,report,menus,features):
    dev=report['development'];x=[];y=[];samples=[]
    for root,m in menus.items():
        for i,aid in enumerate(m['ids']):
            rows=[r for r in dev if r['root']==int(root) and r['action']==aid]
            need(len(rows)==len(DEV)*len(POLICIES) and {(r['seed'],r['policy']) for r in rows}==set((s,p) for s in DEV for p in POLICIES),'development block incomplete')
            target=[float(np.mean([r[k] for r in rows])) for k in ('enemy_loss','own_loss')]
            x.append(features[root][i]);y.append(target);samples.append(dict(root=int(root),action=aid,target=target))
    model=fit(x,y)
    bundle=dict(architecture='901-tanh16-2',scope='root ranker only, experimental',baseline_sha256=R.S.D.MODEL_SHA,
        development_seeds=DEV,policies=POLICIES,parameters=model)
    atomic(a.run/'candidate-model.json',encoded(bundle))
    # Freeze and reload the actual model before ANY exam trial.
    bundle=load(a.run/'candidate-model.json')
    selection={}
    for root,m in menus.items():
        p=predict(bundle['parameters'],features[root])
        selection[root]=dict(chosen=pick(m['ids'],p),predictions=p.tolist(),original=m['original'],random_control=m['random_control'])
    atomic(a.run/'selection.json',encoded(selection))
    atomic(a.run/'development-samples.json',encoded(samples))
    report.update(candidate_sha256=sha(a.run/'candidate-model.json'),selection_sha256=sha(a.run/'selection.json'),development_samples=len(samples),selection=selection)
    return selection

def summarize(rows,menus,selection):
    out=[]
    for root,m in menus.items():
        for policy in POLICIES:
            for name in ('chosen','random_control'):
                aid=selection[root][name];base=m['original'];diff=[]
                for seed in EXAM:
                    def get(action):
                        hit=[z for z in rows if (z['root'],z['action'],z['seed'],z['policy'])==(int(root),action,seed,policy)]
                        need(len(hit)==1,'exam pair coverage');return hit[0]
                    z,b=get(aid),get(base)
                    diff.append({k:z[k]-b[k] for k in ('enemy_loss','own_loss','win')})
                out.append(dict(root=int(root),policy=policy,comparison=name,action=aid,original=base,
                    pairs=len(diff),mean_delta={k:float(np.mean([v[k] for v in diff])) for k in diff[0]},
                    seed_deltas=diff))
    return out

def main():
    p=argparse.ArgumentParser()
    for k in ('root','runtime','roots','run'):p.add_argument('--'+k,type=Path)
    p.add_argument('--approved',type=Path);p.add_argument('--id',type=int)
    p.add_argument('--action',type=int);p.add_argument('--seed',type=int);p.add_argument('--policy',choices=POLICIES)
    p.add_argument('--workers',type=int,default=12);p.add_argument('--worker',action='store_true');p.add_argument('--self-test',action='store_true')
    a=p.parse_args()
    if a.self_test:self_test();return
    if a.worker:worker(a);return
    need(all(getattr(a,k) is not None for k in ('root','runtime','roots','run')),'paths required')
    need(1<=a.workers<=min(12,len(os.sched_getaffinity(0))),'worker limit')
    a.run.mkdir(parents=True,exist_ok=False)
    report=dict(status='FAILED_OR_INTERRUPTED',stage='preflight',development=[],exam=[],promotion=False,
                training_labels=0,scope='five historical roots, restricted three-action menus, seed holdout only')
    def save():atomic(a.run/'report.json',encoded(report))
    def resources(n):
        avail=int(next(x.split()[1] for x in Path('/proc/meminfo').read_text().splitlines() if x.startswith('MemAvailable:')))
        need(avail>=max(16,3*n)*1024**2,'RAM reserve')
        need(shutil.disk_usage(a.run).free>=100*1024**3,'disk reserve')
        need(not (a.run.parent/'STOP').exists(),'STOP requested')
    def launch(job,phase):
        root,aid,seed,policy=job
        lane=a.run/f'{phase}-r{root}-a{aid}-s{seed}-{policy}';lane.mkdir()
        cmd=['bwrap','--die-with-parent','--unshare-pid','--unshare-net','--ro-bind','/','/','--dev','/dev','--proc','/proc','--tmpfs','/tmp','--bind',str(lane),str(lane),'--',sys.executable,'-u',str(Path(__file__).resolve()),'--worker','--id',str(root),'--action',str(aid),'--seed',str(seed),'--policy',policy]
        for k in ('root','runtime','roots','approved'):cmd+=['--'+k,str(getattr(a,k))]
        cmd+=['--run',str(lane)]
        start=time.monotonic()
        with (lane/'worker.log').open('wb') as log:
            proc=subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,timeout=1950)
        need(proc.returncode==0,'worker failed '+str(lane))
        z=load(lane/'result.json')
        need((z['root'],z['action'],z['seed'],z['policy'],z['status'],z['bootstrap_actions'])==(root,aid,seed,policy,'PASS',0),'worker receipt')
        # Compact only, raw lane evidence is kept on the server.
        return {k:z[k] for k in ('root','action','seed','policy','executed','decision_sha256','native_sha256','terminal','enemy_loss','own_loss','win')}|{'wall_seconds':time.monotonic()-start}
    def phase(name,jobs):
        report.update(stage=name);save()
        start=time.monotonic();done=0
        # First four lanes are the integration smoke; the rest automatically use the requested parallelism.
        while done<len(jobs):
            n=min(4 if name=='development' and done==0 else a.workers,len(jobs)-done)
            resources(n)
            with cf.ThreadPoolExecutor(max_workers=n) as pool:
                failed=[]
                for f in cf.as_completed([pool.submit(launch,j,name) for j in jobs[done:done+n]]):
                    try:report[name].append(f.result())
                    except Exception as e:failed.append(repr(e));continue
                    save();k=len(report[name]);elapsed=time.monotonic()-start
                    print('TACTIC001_PROGRESS',name,k,'/',len(jobs),'workers',n,'ETA_s',round(elapsed/k*(len(jobs)-k),1),flush=True)
                need(not failed,'; '.join(failed))
            done+=n
        need(len(report[name])==len(jobs),'phase coverage')
    save()
    try:
        self_test()
        menus,features=inputs(a)
        atomic(a.run/'root-features.json',encoded(features))
        report.update(menus=menus,development_seeds=DEV,exam_seeds=EXAM,policies=POLICIES,engine_sha256=ENGINE,
                      features_sha256=sha(a.run/'root-features.json'),workers=a.workers)
        dev=[(int(r),aid,seed,policy) for seed in DEV for r,m in menus.items() for aid in m['ids'] for policy in POLICIES]
        report['development_planned']=len(dev);save()
        phase('development',dev)
        report['stage']='train';save()
        selection=train(a,report,menus,features);save()
        exam=[(int(r),aid,seed,policy) for seed in EXAM for r,m in menus.items() for aid in sorted({m['original'],m['random_control'],selection[r]['chosen']}) for policy in POLICIES]
        report['exam_planned']=len(exam);save()
        phase('exam',exam)
        need(sha(a.run/'candidate-model.json')==report['candidate_sha256'] and sha(a.run/'selection.json')==report['selection_sha256'],'candidate changed during exam')
        report.update(stage='complete',status='TACTIC001_EXPERIMENT_COMPLETE',paired_exam=summarize(report['exam'],menus,selection))
    except BaseException as e:report['error']=repr(e);raise
    finally:
        save();print('TACTIC001_SUMMARY',a.run/'report.json',report['status'],flush=True)
if __name__=='__main__':main()
