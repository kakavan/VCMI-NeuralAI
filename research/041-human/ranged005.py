#!/usr/bin/env python3
"""RANGED005: exact seeded prefix replay and bounded two-sided tactical interventions."""
import argparse,concurrent.futures as cf,os,subprocess,sys,time
from pathlib import Path
import snapshot001 as S
import snapshot001_worker as W
from import_human041 import atomic,encoded,need
from prepare_roots_r1b import load,sha
HERE=Path(__file__).resolve().parent
PRIOR='7d995ac51b975e7047732e5fc87611deac8989c0d01b4626d1c84e7eed244429'
MATCHES=(('ranged','team'),('team','ranged'),('raid','ranged'))
SEEDS=(993101,993102)
def save(p,z):atomic(p,encoded(z))
def launch(a,j,lane):
    lane.mkdir(parents=True,exist_ok=False);save(lane/'job.json',j)
    cmd=['bwrap','--die-with-parent','--unshare-pid','--unshare-net','--ro-bind','/','/','--dev','/dev','--proc','/proc','--tmpfs','/tmp','--bind',str(lane),str(lane),'--',sys.executable,'-u',str(HERE/'ranged005_worker.py')]
    for k,v in (('runtime',a.runtime),('weights',a.weights),('out',lane),('job',lane/'job.json')):cmd+=['--'+k,str(v)]
    start=time.monotonic()
    with (lane/'worker.log').open('wb') as log:
        proc=subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,timeout=1400)
    need(proc.returncode==0,'RANGED005 worker '+str(lane))
    z=load(lane/'result.json')
    need(z['status']=='PASS' and all(z[k]==j[k] for k in ('mode','attacker','defender','seed','source_lane')),'worker identity')
    need(z['bootstrap_actions']==0 and z['prefix_omitted']==0,'initial snapshot proof')
    return dict(z,lane=str(lane),result_sha256=sha(lane/'result.json'),process_wall_seconds=time.monotonic()-start)
def prepare(a):
    need(sha(a.previous/'report.json')==PRIOR,'RANGED004 report pin')
    p=load(a.previous/'report.json');need(p['status']=='RANGED004_PASS' and len(p['battles'])==256,'approved tournament')
    idx={(z['attacker'],z['defender'],z['seed']):z for z in p['battles']}
    need(len(idx)==256,'tournament coverage')
    jobs=[]
    for att,dfn in MATCHES:
        for seed in SEEDS:
            z=idx[att,dfn,seed];lane=a.previous/z['lane'];j=load(lane/'job.json')
            need(sha(lane/'result.json')==z['result_sha256'] and all(j[k]==z[k] for k in ('attacker','defender','seed','action','contract_sha256')),'source identity')
            j.update(mode='capture',source_lane=str(lane),source_result_sha256=z['result_sha256'])
            name=f'{att}-{dfn}-{seed}';jobs.append((j,a.out/'sources'/name))
    return jobs
def summarize(captures,branches):
    idx={z['source_lane']:z for z in captures}
    rows=[]
    for z in branches:
        b=idx[z['source_lane']];j=load(Path(z['lane'])/'job.json')
        folder=Path(j['capture']);r=load(folder/'capture.json')['root'];s=str(r['side'])
        x,y=z['metrics'][s],b['metrics'][s]
        c=next(c for c in b['captures'] if c['path']==j['capture'])
        need(sha(folder/'opportunities.json')==c['opportunities_sha256'] and
             sha(Path(z['lane'])/'opportunities.json')==z['opportunities_sha256'],'opportunity evidence hash')
        def window(p):
            notes=load(p)['window'];own=[n for n in notes if n['side']==r['side']]
            opp=[n for n in notes if n['side']!=r['side']]
            other=[n for n in own if n['actor']!=r['actor']]
            first=opp[0] if opp else None
            return dict(observed=len(notes),ally_activations=len(own),enemy_activations=len(opp),
                other_ally_followup_legal=sum(n['root_target_attack_count']>0 for n in other),
                other_ally_followup_actual=sum(n['action']['type'] in (3,4) and n['action']['target']==r['target'] for n in other),
                first_enemy_actor=first['actor'] if first else None,
                first_enemy_shooter_targets=len(first['shooter_targets']) if first else None,
                first_enemy_attack_targets=len(first['attack_targets']) if first else None)
        w0,w1=window(folder/'opportunities.json'),window(Path(z['lane'])/'opportunities.json')
        rows.append(dict(source=z['source_lane'],seed=z['seed'],root=r,action=z['intervention'],role=j['role'],
            enemy_gain=100*(x['enemy_loss']-y['enemy_loss']),own_change=100*(x['own_loss']-y['own_loss']),
            win_change=x['win']-y['win'],shooter_remaining_gain=100*(x['own_shooter_remaining']-y['own_shooter_remaining']),
            baseline_metrics=y,alternative_metrics=x,baseline_window=w0,alternative_window=w1,
            first_enemy_same_actor=(w0['first_enemy_actor']==w1['first_enemy_actor']) if w0['first_enemy_actor'] and w1['first_enemy_actor'] else None))
    return rows
def main():
    p=argparse.ArgumentParser()
    for k in ('runtime','weights','previous','out'):p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--workers',type=int,default=12);a=p.parse_args()
    need(1<=a.workers<=min(12,len(os.sched_getaffinity(0))),'worker limit')
    a.out.mkdir(parents=True,exist_ok=False)
    report=dict(status='FAILED_OR_PARTIAL',stage='preflight',training=False,promotion=False,
        scope='six known tournament trajectories; actual prefix replay from initial native snapshot; no intermediate binary or fresh root reseed',
        workers=a.workers,engine=W.ENGINE,model_sha256=W.B,captures=[],branches=[],errors=[])
    start=time.monotonic()
    def checkpoint(stage):report['stage']=stage;save(a.out/'report.json',report)
    checkpoint('preflight')
    try:
        S.resources(a);W.inputs(a);W.adapted_cold()
        jobs=prepare(a);save(a.out/'source-plan.json',[j for j,_ in jobs])
        def pool(items,n,dest,label):
            S.resources(a);begin=time.monotonic();done=0
            with cf.ThreadPoolExecutor(max_workers=n) as ex:
                it=iter(items);pending={}
                def submit():
                    try:j,lane=next(it)
                    except StopIteration:return
                    pending[ex.submit(launch,a,j,lane)]=j
                for _ in range(n):submit()
                while pending:
                    ready,_=cf.wait(pending,return_when=cf.FIRST_COMPLETED)
                    for f in ready:
                        j=pending.pop(f)
                        try:dest.append(f.result());done+=1
                        except Exception as e:report['errors'].append(dict(job=j,error=repr(e)))
                    checkpoint(label)
                    print('RANGED005_PROGRESS',label,done,'/',len(items),'errors',len(report['errors']),
                          'ETA_s',round((time.monotonic()-begin)/max(1,done)*(len(items)-done),1),flush=True)
                    if not report['errors']:
                        for _ in ready:submit()
            need(done==len(items) and not report['errors'],'phase failed '+label)
        pool(jobs,min(6,a.workers),report['captures'],'capture')
        roots=[];extra=[];missing=[]
        for z in sorted(report['captures'],key=lambda x:x['source_lane']):
            j=load(Path(z['lane'])/'job.json');name=Path(z['lane']).name
            for r in z['captures']:
                roots.append(dict(source=name,**r))
                for opt in r['choices']:
                    b=dict(j,mode='branch',capture=r['path'],capture_sha256=r['capture_sha256'],
                           intervention=opt['action'],role=opt['role'])
                    extra.append((b,a.out/'branches'/name/f"step-{r['step']:03d}-a{opt['action']}"))
            for label in ('griffin_support','attacker_raid','defender_raid','attacker_shoot'):
                if not any(r['label']==label for r in z['captures']):missing.append(dict(source=name,label=label))
        need(0<len(roots)<=24 and 0<len(extra)<=48,'bounded root/action coverage')
        report.update(root_count=len(roots),planned_branches=len(extra),missing_categories=missing,
                      no_alternative_roots=[r for r in roots if not r['choices']])
        save(a.out/'roots.json',roots);save(a.out/'plan.json',[j for j,_ in extra])
        pool(extra[:1],1,report['branches'],'branch_smoke')
        pool(extra[1:],a.workers,report['branches'],'branches')
        save(a.out/'paired-summary.json',summarize(report['captures'],report['branches']))
        report.update(status='RANGED005_PASS',executed=sum(z['executed'] for z in report['captures']+report['branches']))
        return 0
    except BaseException as e:report['error']=repr(e);raise
    finally:
        report['wall_seconds']=time.monotonic()-start;checkpoint('complete' if report['status']=='RANGED005_PASS' else 'partial')
        print('RANGED005_SUMMARY',report['status'],len(report['captures']),len(report['branches']),flush=True)
if __name__=='__main__':sys.exit(main())
