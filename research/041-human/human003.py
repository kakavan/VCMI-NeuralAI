#!/usr/bin/env python3
"""HUMAN003: gate six exact cold restores before fresh paired counterfactuals."""
import argparse,concurrent.futures as cf,os,subprocess,sys,time
from pathlib import Path
import numpy as np
import snapshot001 as S
import snapshot001_worker as W
from human002_source import Source
from human003_policy import candidates,SEEDS,COMBO
from ranged005_pair import restore_pair,memory
from import_human041 import atomic,encoded,need,digest
from prepare_roots_r1b import load,sha
HERE=Path(__file__).resolve().parent
PRIOR='5195efa8118923a6b3104299852f758332f39223773e5585dbf66632f8460bc4'
ROOTS=(5,11,15,54,76,78)
def save(p,z):atomic(p,encoded(z))
def prepare(a):
    need(sha(a.previous/'report.json')==PRIOR,'HUMAN002 report pin')
    p=load(a.previous/'report.json');roots=load(a.previous/'roots.json')
    need(p['status']=='HUMAN002_PASS' and roots==p['roots'] and [r['step'] for r in roots]==list(ROOTS),'prior coverage')
    need(sha(a.previous/'discovery/result.json')==p['discovery_result_sha256'],'discovery pin')
    src=Source(a.archive);parity=[];jobs=[];menus=[]
    for r in roots:
        pkg=Path(r['package']);path=Path(r['contract']);step=r['step'];key=r['id']
        need(pkg.is_relative_to(a.previous) and path.is_relative_to(a.previous),'source paths')
        need(sha(path)==r['contract_sha256'] and digest(encoded(S.package_inventory(pkg)))==r['package_sha256'],'sealed source package')
        contract=load(path);m=load(pkg/'roots/root-0/manifest.json')
        need(contract['id']==key and contract['package_sha256']==r['package_sha256'] and contract['step']==step and contract['root_side']==0,'contract identity')
        base=pkg.parent/'base';b=load(base/'result.json')
        need(b==r['base'],'base result pin')
        capdir=a.previous/'discovery/captures'/f'step-{step:03d}';cap=load(capdir/'capture.json');rows=load(capdir/'legal-menu.json')
        need(sha(capdir/'root-request.json')==m['root_request_sha256']==cap['request_sha256'] and sha(capdir/'legal-menu.json')==cap['legal_sha256'],'captured legal menu')
        need([x['id'] for x in rows]==m['legal_ids'] and cap['recorded']==r['human_action']==m['chosen'],'recorded action')
        old=max(k for k in src.ai_by_step if k<step)
        state=src.ai_by_step[old]['evidence']['hybrid']['memory_after']
        need(memory(restore_pair(('base','ranged'),state))==state,'defender memory transport')
        opts=candidates(key,cap,rows);focus=cap['action']['target']
        menus.append(dict(root_id=key,step=step,recorded=cap['recorded'],greedy=cap['greedy005'],choices=opts,focus_target=focus,
            root_round=cap['round'],root_actor=cap['actor'],defender_memory=state,memory_source_step=old))
        common=dict(root_id=key,step=step,package=str(pkg),contract=str(path),contract_sha256=r['contract_sha256'],
            root_request_sha256=m['root_request_sha256'],reference=str(base),policy='greedy005',variant='recorded',
            root_round=cap['round'],root_actor=cap['actor'],focus_target=focus,greedy=cap['greedy005'],defender_memory=state)
        parity.append(dict(common,mode='parity',seed=0,action=cap['recorded']))
        for seed in SEEDS:
            for c in opts:
                for mode in ('natural','coordinated') if key in COMBO else ('natural',):
                    jobs.append(dict(common,mode='branch',seed=seed,continuation=mode,**c))
    need(len(parity)==6 and 0<len(jobs)<=432,'bounded experiment')
    save(a.out/'roots.json',menus);save(a.out/'source-plan.json',parity);save(a.out/'plan.json',jobs)
    return parity,jobs,menus
def launch(a,j):
    lane=a.out/('parity' if j['mode']=='parity' else 'battles')/j['root_id']/('recorded' if j['mode']=='parity' else f"a{j['action']}-s{j['seed']}-{j['continuation']}")
    lane.mkdir(parents=True,exist_ok=False);save(lane/'job.json',j)
    cmd=['bwrap','--die-with-parent','--unshare-pid','--unshare-net','--ro-bind','/','/','--dev','/dev','--proc','/proc','--tmpfs','/tmp','--bind',str(lane),str(lane),'--',sys.executable,'-u',str(HERE/'human003_worker.py')]
    for k,v in (('runtime',a.runtime),('weights',a.weights),('out',lane),('job',lane/'job.json')):cmd+=['--'+k,str(v)]
    start=time.monotonic()
    with (lane/'worker.log').open('wb') as log:proc=subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,timeout=1400)
    need(proc.returncode==0,'HUMAN003 worker '+str(lane))
    z=load(lane/'result.json')
    need(z['status']=='PASS' and all(z[k]==j[k] for k in ('root_id','seed','action','mode','contract_sha256')),'result identity')
    need(z['bootstrap_actions']==0 and z['prefix_omitted']==j['step']-1,'restore proof')
    if j['mode']=='branch':need(z['continuation']==j['continuation'],'continuation identity')
    return dict(z,lane=str(lane),result_sha256=sha(lane/'result.json'),process_wall_seconds=time.monotonic()-start)
def summarize(rows,menus,jobs):
    idx={(z['root_id'],z['action'],z['seed'],z['continuation']):z for z in rows}
    need(len(idx)==len(rows)==len(jobs) and set(idx)=={(j['root_id'],j['action'],j['seed'],j['continuation']) for j in jobs},'exact schedule')
    rng=np.random.default_rng(20261226);boot=rng.integers(0,len(SEEDS),(4000,len(SEEDS)))
    def est(v):
        x=np.asarray(v,float);lo,hi=np.quantile(x[boot].mean(1),[.025,.975])
        return dict(mean=float(x.mean()),ci95=[float(lo),float(hi)],pairs=x.tolist())
    out=[]
    for m in menus:
        k=m['root_id'];modes=('natural','coordinated') if k in COMBO else ('natural',)
        for s in SEEDS:
            need(len({z['pre_action_rng'] for z in rows if z['root_id']==k and z['seed']==s})==1,'paired root RNG')
        cells=[]
        for c in m['choices']:
            for mode in modes:
                rr=[idx[k,c['action'],s,mode] for s in SEEDS]
                def delta(anchor,anchor_mode):
                    return {name:est([100*(r[name]-idx[k,anchor,s,anchor_mode][name]) for r,s in zip(rr,SEEDS)]) for name in ('own_loss','enemy_loss','win')}
                cells.append(dict(action=c['action'],roles=c['roles'],continuation=mode,wins=sum(r['win'] for r in rr),
                    means={name:float(np.mean([100*r[name] for r in rr])) for name in ('own_loss','enemy_loss')},
                    versus_human=delta(m['recorded'],mode),versus_greedy=delta(m['greedy'],mode),
                    versus_natural=delta(c['action'],'natural') if mode=='coordinated' else None,
                    observed_actor_deaths=sum(r['local']['actor_destroyed_observed'] for r in rr),
                    focus_alive_after=sum(r['local']['focus_alive_after'] is True for r in rr),
                    focus_retaliation_spent_after=sum(r['local']['focus_retaliation_before'] is True and r['local']['focus_retaliation_after'] is False for r in rr),
                    mean_other_ally_hits=float(np.mean([r['local']['same_round_other_ally_hits'] for r in rr])),
                    mean_other_ally_no_counter_opportunities=float(np.mean([r['local']['same_round_other_ally_hits_without_ordinary_retaliation'] for r in rr])),
                    coordinated_overrides=sum(r['local']['coordinated_overrides'] for r in rr)))
        out.append(dict(root_id=k,cells=cells))
    return out
def main():
    p=argparse.ArgumentParser()
    for k in ('runtime','weights','previous','archive','out'):p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--workers',type=int,default=12);a=p.parse_args()
    need(1<=a.workers<=min(12,len(os.sched_getaffinity(0))),'worker limit')
    a.out.mkdir(parents=True,exist_ok=False)
    report=dict(status='FAILED_OR_PARTIAL',stage='preflight',training=False,training_labels=0,promotion=False,
        engine=W.ENGINE,model_sha256=W.B,workers=a.workers,seeds=SEEDS,parity=[],battles=[],errors=[])
    start=time.monotonic()
    def checkpoint(stage):report['stage']=stage;save(a.out/'report.json',report)
    checkpoint('preflight')
    try:
        S.resources(a);W.inputs(a);W.adapted_cold()
        parity,jobs,menus=prepare(a);report['planned']=len(jobs);checkpoint('parity')
        def pool(items,n,dest,label):
            S.resources(a);begin=time.monotonic();done=0
            with cf.ThreadPoolExecutor(max_workers=n) as ex:
                it=iter(items);pending={}
                def submit():
                    try:j=next(it)
                    except StopIteration:return
                    pending[ex.submit(launch,a,j)]=j
                for _ in range(n):submit()
                while pending:
                    ready,_=cf.wait(pending,return_when=cf.FIRST_COMPLETED)
                    for f in ready:
                        j=pending.pop(f)
                        try:dest.append(f.result());done+=1
                        except Exception as e:report['errors'].append(dict(job=j,error=repr(e)))
                    checkpoint(label)
                    print('HUMAN003_PROGRESS',label,done,'/',len(items),'errors',len(report['errors']),
                          'ETA_s',round((time.monotonic()-begin)/max(1,done)*(len(items)-done),1),flush=True)
                    if not report['errors']:
                        for _ in ready:submit()
            need(done==len(items) and not report['errors'],'phase failed '+label)
        pool(parity,min(6,a.workers),report['parity'],'parity')
        pool([j for j in jobs if j['seed']==SEEDS[0]],a.workers,report['battles'],'smoke')
        pool([j for j in jobs if j['seed']!=SEEDS[0]],a.workers,report['battles'],'branches')
        save(a.out/'paired-summary.json',summarize(report['battles'],menus,jobs))
        report.update(status='HUMAN003_PASS',executed=sum(z['executed'] for z in report['battles']),
            omitted=sum(z['prefix_omitted'] for z in report['battles']),parity_executed=sum(z['executed'] for z in report['parity']))
        return 0
    except BaseException as e:report['error']=repr(e);raise
    finally:
        report['wall_seconds']=time.monotonic()-start;checkpoint('complete' if report['status']=='HUMAN003_PASS' else 'partial')
        print('HUMAN003_SUMMARY',report['status'],len(report['parity']),len(report['battles']),flush=True)
if __name__=='__main__':sys.exit(main())
