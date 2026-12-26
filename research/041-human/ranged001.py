#!/usr/bin/env python3
"""RANGED001: paired full equal-army battles from one verified initial snapshot."""
import argparse,concurrent.futures as cf,os,subprocess,sys,time,statistics
from pathlib import Path
import numpy as np
import snapshot001 as S
import snapshot001_worker as W
import snapshot002 as B
import snapshot003 as N
import ranged001_worker as RW
from import_human041 import atomic,encoded,digest,need
from prepare_roots_r1b import load,sha
HERE=Path(__file__).resolve().parent
SEEDS=tuple(range(990101,990117))
VARIANTS=('raid','hold','ranged','tempo','team')
ARMS=1+2*len(VARIANTS)
TOTAL=ARMS*len(SEEDS)
def save(p,z):atomic(p,encoded(z))
def make_job(r,variant,s,seed,action):
    return dict(root_id=r['id'],action=action,seed=seed,policy='greedy005',step=r['step'],package=r['package'],
        contract=r['contract'],contract_sha256=r['contract_sha256'],root_request_sha256=r['root_request_sha256'],
        variant=variant,tactic_side=s)
def launch(a,out,j):
    out.mkdir(parents=True,exist_ok=False);save(out/'job.json',j)
    cmd=['bwrap','--die-with-parent','--unshare-pid','--unshare-net','--ro-bind','/','/','--dev','/dev','--proc','/proc','--tmpfs','/tmp','--bind',str(out),str(out),'--',sys.executable,'-u',str(HERE/'ranged001_worker.py')]
    for k,v in (('runtime',a.runtime),('weights',a.weights),('out',out),('job',out/'job.json')):cmd+=['--'+k,str(v)]
    start=time.monotonic()
    with (out/'worker.log').open('wb') as log:
        proc=subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,timeout=1400)
    need(proc.returncode==0,'battle worker failed '+str(out))
    z=load(out/'result.json')
    need(z['status']=='PASS' and all(z[k]==j[k] for k in ('root_id','action','seed','policy','contract_sha256','variant','tactic_side')),'battle identity')
    need(z['bootstrap_actions']==0 and z['prefix_omitted']==0 and z['snapshot_sha256']==j['root_request_sha256'],'initial snapshot identity')
    return dict(z,process_wall_seconds=time.monotonic()-start,result_sha256=sha(out/'result.json'),lane=str(out.relative_to(a.out)))
def summary(rows,seeds=SEEDS):
    idx={(z['variant'],z['tactic_side'],z['seed']):z for z in rows}
    need(len(idx)==ARMS*len(seeds)==len(rows),'paired full-battle coverage')
    def avg(v):return float(np.mean(v))
    result=[]
    rng=np.random.default_rng(20261226)
    draws=rng.integers(0,len(seeds),size=(4000,len(seeds)))
    for s in (0,1):
        for variant in VARIANTS:
            pairs=[]
            for seed in seeds:
                a=idx[variant,s,seed]['metrics'][str(s)];b=idx['control',-1,seed]['metrics'][str(s)]
                need(idx[variant,s,seed]['pre_action_rng']==idx['control',-1,seed]['pre_action_rng'],'paired initial seed state')
                pairs.append(dict(seed=seed,enemy_gain=100*(a['enemy_loss']-b['enemy_loss']),own_change=100*(a['own_loss']-b['own_loss']),
                    win_change=a['win']-b['win'],shooter_remaining_gain=100*(a['own_shooter_remaining']-b['own_shooter_remaining']),
                    enemy_shooter_remaining_change=100*(a['enemy_shooter_remaining']-b['enemy_shooter_remaining']),
                    archangel_remaining_change=a['archangel_remaining']-b['archangel_remaining'],
                    supremacy_change=int(a['supremacy'] is not None)-int(b['supremacy'] is not None)))
            ds={}
            for key in pairs[0]:
                if key=='seed':continue
                v=np.array([p[key] for p in pairs]);ds[key]=dict(mean=avg(v),ci95=np.quantile(v[draws].mean(1),[.025,.975]).tolist())
            aa=[idx[variant,s,t]['metrics'][str(s)] for t in seeds];bb=[idx['control',-1,t]['metrics'][str(s)] for t in seeds]
            from collections import Counter
            reasons=Counter()
            for a in aa:reasons.update(a['reasons'])
            result.append(dict(side=s,variant=variant,pairs=pairs,delta=ds,wins=sum(a['win'] for a in aa),control_wins=sum(b['win'] for b in bb),
                supremacy=sum(a['supremacy'] is not None for a in aa),control_supremacy=sum(b['supremacy'] is not None for b in bb),
                reasons=dict(reasons),mean_enemy_loss=100*avg([a['enemy_loss'] for a in aa]),mean_own_loss=100*avg([a['own_loss'] for a in aa]),
                mean_own_shooters_remaining=100*avg([a['own_shooter_remaining'] for a in aa]),
                opponent_guard_moves=sum(a['opponent_guard_moves'] for a in aa),
                opponent_moves=sum(a['opponent_moves'] for a in aa),
                frontline_advances=sum(a['non_archangel_melee_moves_forward'] for a in aa),
                sorties=sum(len(a['sorties']) for a in aa),
                secondary_sorties=sum(v['actor'].split(':')[1]!='6' for a in aa for v in a['sorties']),
                observed_returns=sum(v['observed_return_hexes'] is not None for a in aa for v in a['sorties']),
                immediate_next_activation=sum(v['enemy_activations']==0 and v['next_activation'] is not None for a in aa for v in a['sorties'])))
    # Direct paired differences for the two additions, without using independent controls twice.
    direct=[]
    for s in (0,1):
        for v,ref in (('tempo','ranged'),('team','tempo')):
            aa=[idx[v,s,k]['metrics'][str(s)] for k in seeds]
            bb=[idx[ref,s,k]['metrics'][str(s)] for k in seeds]
            delta={}
            for name,metric,scale in (('enemy_gain','enemy_loss',100),('own_change','own_loss',100),('win_change','win',1)):
                x=np.array([scale*(a[metric]-b[metric]) for a,b in zip(aa,bb)])
                delta[name]=dict(mean=avg(x),ci95=np.quantile(x[draws].mean(1),[.025,.975]).tolist())
            direct.append(dict(side=s,variant=v,reference=ref,delta=delta))
    return dict(vs_base=result,direct=direct)
def main():
    p=argparse.ArgumentParser()
    for k in ('runtime','weights','source','out'):p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--workers',type=int,default=12);a=p.parse_args()
    need(1<=a.workers<=min(12,len(os.sched_getaffinity(0))),'worker limit')
    a.out.mkdir(parents=True,exist_ok=False)
    report=dict(status='FAILED_OR_PARTIAL',stage='preflight',training=False,promotion=False,
        scope='equal native B13 Castle armies, both sides frozen TACTIC002 B, scripted strategy ablations',
        engine=W.ENGINE,model_sha256=W.B,seeds=SEEDS,workers=a.workers,battles=[],errors=[])
    start=time.monotonic()
    def checkpoint(stage):report['stage']=stage;save(a.out/'report.json',report)
    checkpoint('preflight')
    try:
        S.resources(a);W.inputs(a);W.adapted_cold()
        roots,cases,packages=N.seal(a)
        r=next(r for r in roots if r['id']=='early-1');need(r['step']==1 and r['side']==0,'initial root')
        arms=[('control',-1)]+[(v,s) for s in (0,1) for v in VARIANTS]
        initial={}
        for v,s in arms:
            initial[v,s]=RW.first_action(a.runtime,a.weights,Path(r['package']),v,s)
        need(initial['control',-1]['chosen']==r['baseline'],'original root policy')
        need(initial['ranged',0]['reason']=='raid_wait' and initial['raid',0]['reason']=='raid_wait','opening wait not applied')
        need(initial['tempo',0]['reason']=='tempo_wait' and initial['team',0]['reason']=='tempo_wait','tempo opening wait')
        save(a.out/'initial-policy.json',[dict(variant=v,tactic_side=s,**n) for (v,s),n in initial.items()])
        # One exact known control before all new seeds.
        old=next(c for c in cases if c['root_id']=='early-1' and c['variant']=='base')
        reg=make_job(r,'control',-1,W.SEEDS[0],initial['control',-1]['chosen'])
        checkpoint('regression')
        z=launch(a,a.out/'regression',reg);B.compare(old,'cold',z,z['seed']);report['regression']=z
        jobs=[make_job(r,v,s,seed,initial[v,s]['chosen']) for seed in SEEDS for v,s in arms]
        save(a.out/'plan.json',jobs);report['planned']=len(jobs);need(len(jobs)==TOTAL,'schedule')
        def phase(items,workers,name):
            checkpoint(name)
            with cf.ThreadPoolExecutor(max_workers=workers) as pool:
                it=iter(items);pending={}
                def submit():
                    try:j=next(it)
                    except StopIteration:return
                    lane=a.out/'battles'/f"{j['variant']}-side{j['tactic_side']}-s{j['seed']}"
                    pending[pool.submit(launch,a,lane,j)]=j
                for _ in range(workers):submit()
                while pending:
                    ready,_=cf.wait(pending,return_when=cf.FIRST_COMPLETED)
                    for f in ready:
                        j=pending.pop(f)
                        try:report['battles'].append(f.result())
                        except Exception as e:report['errors'].append(dict(job=j,error=repr(e)))
                    checkpoint(name)
                    n=len(report['battles']);print('RANGED001_PROGRESS',n,'/'+str(TOTAL),'errors',len(report['errors']),flush=True)
                    if not report['errors']:
                        for _ in ready:submit()
            need(not report['errors'],'battle failures')
        phase(jobs[:ARMS],min(ARMS,a.workers),'smoke')
        smoke=summary(report['battles'],SEEDS[:1]);save(a.out/'smoke-summary.json',smoke)
        full=[x for x in report['battles'] if x['variant']=='ranged']
        need(any(z['metrics'][str(z['tactic_side'])]['reasons'].get('raid_wait',0)>0 for z in full),'no executed wait in full policy smoke')
        S.resources(a);phase(jobs[ARMS:],a.workers,'battles')
        save(a.out/'paired-summary.json',summary(report['battles']))
        for path,h in packages.items():need(digest(encoded(S.package_inventory(Path(path))))==h,'source package changed')
        report.update(status='RANGED001_PASS',executed=sum(z['executed'] for z in report['battles']))
        return 0
    except BaseException as e:report['error']=repr(e);raise
    finally:
        report['wall_seconds']=time.monotonic()-start;checkpoint('complete' if report['status']=='RANGED001_PASS' else 'partial')
        print('RANGED001_SUMMARY',report['status'],len(report['battles']),'/112',flush=True)
if __name__=='__main__':sys.exit(main())
