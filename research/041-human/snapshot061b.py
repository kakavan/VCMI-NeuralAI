#!/usr/bin/env python3
"""SNAPSHOT061B: nonattack interventions from sealed shooter roots."""
import argparse,concurrent.futures as cf,os,shutil,subprocess,sys,time,statistics
from pathlib import Path
import snapshot061 as T
import snapshot001 as S
import snapshot001_worker as W
import night056 as N
from snapshot061_state import pack_state,restore_state
from ranged002_worker import lines
from import_human041 import atomic,encoded,digest,need
from prepare_roots_r1b import load,sha
HERE=Path(__file__).resolve().parent
PRIOR='2f35acd233c641c589ff5a547b46509e78d55e6ac5c5eb0ecaf065742fb979c2'
SEEDS=(1001001,1001002)
CONTROL_SEED=1000801
def save(p,z):atomic(p,encoded(z))
def select_actions(m,baseline):
    need(m['action_types'][str(baseline)]==4 and baseline in m['legal_ids'],'original shot')
    out=[baseline]
    for kind in (0,1,2):
        v=[aid for aid in m['legal_ids'] if m['action_types'][str(aid)]==kind]
        if v:out.append(min(v))
    return out
def prepare(a):
    need(sha(a.previous/'report.json')==PRIOR,'LESSON062A source pin')
    r=load(a.previous/'report.json')
    need(r['status']=='LESSON062A_COMPLETE' and r['roots']==6 and r['unique_branches']==336 and r['repeats']==12,'source completed')
    old=load(a.previous/'roots.json');need(len(old)==6,'source roots')
    idx={(z['root_id'],z['action'],z['seed'],z['repeat']):z for z in r['branches']}
    need(len(idx)==348,'source branch coverage')
    roots=[];controls=[];jobs=[];dest=a.out/'roots';dest.mkdir()
    for x in old:
        src=Path(x['package']);need(src.is_relative_to(a.previous),'source package')
        need(digest(encoded(S.package_inventory(src)))==x['package_sha256'],'source seal')
        folder=dest/x['id'];folder.mkdir();pkg=folder/'package';shutil.copytree(src,pkg)
        need(digest(encoded(S.package_inventory(pkg)))==x['package_sha256'],'copied seal')
        need(sha(pkg/'policy-state.json')==x['state_sha256'],'policy pin')
        path=folder/'contract.json';shutil.copy2(Path(x['contract']),path)
        need(sha(path)==x['contract_sha256'],'contract pin')
        m=load(pkg/'roots/root-0/manifest.json');baseline=x['baseline'];menu=select_actions(m,baseline)
        need(len(menu)>=2,'no supported alternatives at '+x['id'])
        root=dict(x,package=str(pkg),contract=str(path),menu=menu,action_kinds={str(i):m['action_types'][str(i)] for i in menu},
            missing_kinds=[k for k in (0,1,2) if k not in [m['action_types'][str(i)] for i in menu]])
        roots.append(root)
        common={k:root[k] for k in ('step','package','package_sha256','state_sha256','baseline','attacker','defender','enabled','root_request_sha256','contract','contract_sha256')}
        def job(seed,aid,repeat=0):
            return dict(common,root_id=root['id'],seed=seed,action=aid,policy='greedy005',repeat=repeat)
        z=idx[x['id'],baseline,CONTROL_SEED,0];lane=Path(z['lane'])
        need(lane.is_relative_to(a.previous) and sha(lane/'result.json')==z['result_sha256'],'prior baseline result')
        controls.append(dict(job=job(CONTROL_SEED,baseline),expected={k:z[k] for k in (*N.SAME,'reseed','roll','audit_sha256','intervention_sha256')}))
        for seed in SEEDS:
            for aid in menu:jobs.append(job(seed,aid))
        for aid in (baseline,menu[1]):jobs.append(job(SEEDS[0],aid,1))
    save(a.out/'roots.json',roots);save(a.out/'source-plan.json',controls);save(a.out/'plan.json',jobs)
    return roots,controls,jobs
def launch(a,j):
    N.resource(a)
    out=a.out/'branches'/f"{j['root_id']}-a{j['action']}-s{j['seed']}-r{j['repeat']}"
    out.mkdir(parents=True,exist_ok=False);save(out/'job.json',j)
    cmd=['bwrap','--die-with-parent','--unshare-pid','--unshare-net','--ro-bind','/','/','--dev','/dev','--proc','/proc','--tmpfs','/tmp','--bind',str(out),str(out),'--',sys.executable,'-u',str(HERE/'snapshot061b_worker.py')]
    for k,v in (('runtime',a.runtime),('weights',a.weights),('out',out),('job',out/'job.json')):cmd+=['--'+k,str(v)]
    with (out/'worker.log').open('wb') as log:
        proc=subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,timeout=1400)
    need(proc.returncode==0,'branch failure '+str(out))
    z=load(out/'result.json');need(z['status']=='PASS' and all(z[k]==j[k] for k in ('root_id','action','seed','contract_sha256','package_sha256','state_sha256')),'branch identity')
    need(z['bootstrap_actions']==0 and z['prefix_omitted']==j['step']-1 and z['snapshot_sha256']==j['root_request_sha256'],'restore identity')
    return dict(z,repeat=j['repeat'],lane=str(out),result_sha256=sha(out/'result.json'))
def summarize(roots,rows):
    idx={(z['root_id'],z['action'],z['seed'],z['repeat']):z for z in rows};need(len(idx)==len(rows),'duplicate branch')
    comparisons=[]
    for r in roots:
        for seed in SEEDS:
            block=[idx[r['id'],aid,seed,0] for aid in r['menu']]
            need(len({z['pre_action_rng'] for z in block})==1,'paired root RNG')
        for aid in r['menu']:
            if aid==r['baseline']:continue
            pairs=[]
            for seed in SEEDS:
                b=idx[r['id'],r['baseline'],seed,0];v=idx[r['id'],aid,seed,0]
                pairs.append(dict(seed=seed,own_loss_delta_pp=100*(v['own_loss']-b['own_loss']),
                    enemy_loss_delta_pp=100*(v['enemy_loss']-b['enemy_loss']),win_delta=v['win']-b['win']))
            keys=('own_loss_delta_pp','enemy_loss_delta_pp','win_delta')
            comparisons.append(dict(root_id=r['id'],source=r['source'],action=aid,baseline=r['baseline'],
                pairs=pairs,mean={k:statistics.mean(x[k] for x in pairs) for k in keys},
                pareto_better=sum(x['own_loss_delta_pp']<=0 and x['enemy_loss_delta_pp']>=0 and x['win_delta']>=0 and any(x[k]!=0 for k in keys) for x in pairs),
                pareto_worse=sum(x['own_loss_delta_pp']>=0 and x['enemy_loss_delta_pp']<=0 and x['win_delta']<=0 and any(x[k]!=0 for k in keys) for x in pairs)))
    reps=[z for z in rows if z['repeat']==1];need(len(reps)==12,'repeat coverage')
    for z in reps:
        b=idx[z['root_id'],z['action'],z['seed'],0]
        need(all(z[k]==b[k] for k in (*N.SAME,'reseed','roll','audit_sha256','intervention_sha256')),'seeded repeat parity')
    return comparisons
def main():
    p=argparse.ArgumentParser()
    for k in ('runtime','weights','previous','out'):p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--workers',type=int,default=12);a=p.parse_args()
    need(1<=a.workers<=min(12,len(os.sched_getaffinity(0))),'worker limit')
    a.out.mkdir(parents=True,exist_ok=False);atomic(a.out/'code-ref.txt',subprocess.check_output(['git','-C',str(HERE),'rev-parse','HEAD']))
    start=time.monotonic();report=dict(status='FAILED_OR_PARTIAL',stage='preflight',training=False,promotion=False,training_labels=0,errors=[],branches=[])
    def checkpoint(stage):
        report.update(stage=stage,wall_seconds=time.monotonic()-start);save(a.out/'report.json',report)
    checkpoint('preflight')
    try:
        N.resource(a);W.inputs(a);W.adapted_cold()
        roots,controls,jobs=prepare(a);report['planned']=len(jobs);report['controls']=[];checkpoint('controls')
        with cf.ThreadPoolExecutor(max_workers=a.workers) as pool:
            pending={pool.submit(launch,a,c['job']):c for c in controls}
            for f in cf.as_completed(pending):
                c=pending[f];z=f.result()
                need(all(z[k]==v for k,v in c['expected'].items()),'baseline seeded control divergence')
                report['controls'].append(z);checkpoint('controls')
                print('SNAPSHOT061B_CONTROL',len(report['controls']),'/',len(controls),flush=True)
        need(len(report['controls'])==6,'controls complete')
        checkpoint('branches')
        with cf.ThreadPoolExecutor(max_workers=a.workers) as pool:
            it=iter(jobs);pending={};stop=False
            def submit():
                try:j=next(it)
                except StopIteration:return
                pending[pool.submit(launch,a,j)]=j
            for _ in range(a.workers):submit()
            while pending:
                done,_=cf.wait(pending,return_when=cf.FIRST_COMPLETED)
                for f in done:
                    j=pending.pop(f)
                    try:report['branches'].append(f.result())
                    except Exception as e:report['errors'].append(dict(job=j,error=repr(e)));stop=True
                try:N.resource(a)
                except Exception as e:report['stop_reason']=repr(e);stop=True
                checkpoint('branches')
                print('SNAPSHOT061B_PROGRESS',len(report['branches']),'/',len(jobs),'errors',len(report['errors']),flush=True)
                if not stop:
                    for _ in done:submit()
        need(len(report['branches'])==len(jobs) and not report['errors'],'incomplete branches')
        rows=report['branches'];pairs=summarize(roots,rows);save(a.out/'paired-summary.json',pairs)
        for r in roots:need(digest(encoded(S.package_inventory(Path(r['package']))))==r['package_sha256'],'input package changed')
        kinds=sorted({z['actual_kind'] for z in rows if z['intervention'] and z['repeat']==0})
        report.update(status='SNAPSHOT061B_COMPLETE',roots=len(roots),unique_branches=len(rows)-12,repeats=12,
            comparisons=len(pairs),executed=sum(z['executed'] for z in rows),
            tested_nonattack_kinds=kinds,all_three_kinds_covered=kinds==[0,1,2],
            scope='protected shooter roots only; seeded restore, nonattack intervention engineering pilot; no seeded source capture or training labels')
        checkpoint('complete');return 0
    except BaseException as e:report['error']=repr(e);checkpoint('partial');raise
if __name__=='__main__':sys.exit(main())
