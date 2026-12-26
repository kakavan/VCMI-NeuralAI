#!/usr/bin/env python3
"""RANGED006: old deterministic regression, new matched complete factorial tournament."""
import argparse,concurrent.futures as cf,os,subprocess,sys,time
from pathlib import Path
import snapshot001 as S
import snapshot001_worker as W
from ranged006_policy import CONTEXTS,SEEDS,FACTORS,BITS
from ranged006_stats import summary
from import_human041 import atomic,encoded,need,digest
from prepare_roots_r1b import load,sha
HERE=Path(__file__).resolve().parent
PRIOR='84375486a14c7fbf89e4526f7299c6d07c3a2502595cbc460a4ab95569dac34b'
SAME=('executed','decision_sha256','native_sha256','terminal','root_post','pre_action_rng','audit_sha256')
OLD_SEEDS=(993101,993102)
# Expected old action IDs are regression assertions ONLY, never policy inputs.
OLD_SINGLES={('team','ranged',0):{1:(3,609),2:(7,1055),4:(17,943)},
             ('ranged','team',0):{1:(3,1049),2:(7,1044)},
             ('raid','ranged',1):{4:(16,1007)}}
def save(p,z):atomic(p,encoded(z))
def prepare(a):
    need(sha(a.previous/'report.json')==PRIOR,'approved RANGED005 report')
    p=load(a.previous/'report.json')
    need(p['status']=='RANGED005_PASS' and len(p['captures'])==6 and len(p['branches'])==40,'approved prior coverage')
    idx={(z['attacker'],z['defender'],z['seed']):z for z in p['captures']}
    alternatives={(z['attacker'],z['defender'],z['seed'],z['intervention_step'],z['intervention']):z for z in p['branches']}
    def verify(z):
        path=Path(z['lane'])/'result.json'
        need(path.is_relative_to(a.previous) and sha(path)==z['result_sha256'],'prior result digest')
        j=load(path.parent/'job.json')
        need(all(z[k]==j[k] for k in ('attacker','defender','seed','action','contract_sha256')),'prior job identity')
        return j
    def make(j,context,seed,m):
        keys=('root_id','action','policy','step','package','contract','contract_sha256','root_request_sha256','attacker','defender')
        return dict({k:j[k] for k in keys},seed=seed,focal_side=context[2],mask=m)
    regress=[];jobs=[]
    for c in CONTEXTS:
        for seed in OLD_SEEDS:
            z=idx[(*c[:2],seed)];j=verify(z)
            regress.append((make(j,c,seed,0),z))
            for m,(step,aid) in OLD_SINGLES[c].items():
                old=alternatives[(*c[:2],seed,step,aid)]
                verify(old);regress.append((make(j,c,seed,m),old))
        j=verify(idx[(*c[:2],OLD_SEEDS[0])])
        for seed in SEEDS:
            for m in range(8):jobs.append(make(j,c,seed,m))
    need(len(regress)==18 and len(jobs)==384,'fixed schedule')
    return regress,jobs
def name(j):
    return f"{j['attacker']}-{j['defender']}-f{j['focal_side']}-s{j['seed']}-m{j['mask']}"
def launch(a,j,lane):
    lane.mkdir(parents=True,exist_ok=False);save(lane/'job.json',j)
    cmd=['bwrap','--die-with-parent','--unshare-pid','--unshare-net','--ro-bind','/','/','--dev','/dev','--proc','/proc','--tmpfs','/tmp','--bind',str(lane),str(lane),'--',sys.executable,'-u',str(HERE/'ranged006_worker.py')]
    for k,v in (('runtime',a.runtime),('weights',a.weights),('out',lane),('job',lane/'job.json')):cmd+=['--'+k,str(v)]
    start=time.monotonic()
    with (lane/'worker.log').open('wb') as log:
        proc=subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,timeout=1400)
    need(proc.returncode==0,'RANGED006 worker '+str(lane))
    z=load(lane/'result.json')
    need(z['status']=='PASS' and all(z[k]==j[k] for k in ('attacker','defender','focal_side','mask','seed','action','contract_sha256')),'worker identity')
    need(z['bootstrap_actions']==0 and z['prefix_omitted']==0 and z['snapshot_sha256']==j['root_request_sha256'],'initial snapshot proof')
    need(sha(lane/'factor-events.json')==z['factor_sha256'],'factor evidence digest')
    return dict(z,lane=str(lane),result_sha256=sha(lane/'result.json'),process_wall_seconds=time.monotonic()-start)
def main():
    p=argparse.ArgumentParser()
    for k in ('runtime','weights','previous','out'):p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--workers',type=int,default=12);a=p.parse_args()
    need(1<=a.workers<=min(12,len(os.sched_getaffinity(0))),'worker limit')
    a.out.mkdir(parents=True,exist_ok=False)
    report=dict(status='FAILED_OR_PARTIAL',stage='preflight',training=False,promotion=False,
        scope='3 ordered B13 matchups, one focal side, fixed 2^3 first-round policy assignment, 16 new matched initial seeds',
        workers=a.workers,engine=W.ENGINE,model_sha256=W.B,seeds=SEEDS,contexts=CONTEXTS,
        regression=[],battles=[],errors=[])
    start=time.monotonic()
    def checkpoint(stage):report['stage']=stage;save(a.out/'report.json',report)
    checkpoint('preflight')
    try:
        S.resources(a);W.inputs(a);W.adapted_cold()
        regress,jobs=prepare(a)
        save(a.out/'source-plan.json',[dict(job=j,expected={k:b[k] for k in SAME},source=b['lane']) for j,b in regress])
        save(a.out/'plan.json',jobs)
        def reg(item):
            j,b=item;z=launch(a,j,a.out/'regression'/name(j))
            need(all(z[k]==b[k] for k in SAME),'old trace parity '+name(j))
            if j['mask']:
                f=next(f for f in FACTORS if BITS[f]==j['mask']);v=z['factors'][f]
                need(z['applied_count']==1 and v['status']=='applied' and (v['step'],v['actual_action'])==(b['intervention_step'],b['intervention']),'old factor parity')
            else:need(z['applied_count']==0,'baseline regression changed')
            return z
        def pool(items,n,fn,dest,label):
            S.resources(a);begin=time.monotonic();done=0
            with cf.ThreadPoolExecutor(max_workers=n) as ex:
                it=iter(items);pending={}
                def submit():
                    try:item=next(it)
                    except StopIteration:return
                    pending[ex.submit(fn,item)]=item
                for _ in range(n):submit()
                while pending:
                    ready,_=cf.wait(pending,return_when=cf.FIRST_COMPLETED)
                    for f in ready:
                        item=pending.pop(f)
                        try:dest.append(f.result());done+=1
                        except Exception as e:report['errors'].append(dict(item=item[0] if label=='regression' else item,error=repr(e)))
                    checkpoint(label)
                    print('RANGED006_PROGRESS',label,done,'/',len(items),'errors',len(report['errors']),
                          'ETA_s',round((time.monotonic()-begin)/max(1,done)*(len(items)-done),1),flush=True)
                    if not report['errors']:
                        for _ in ready:submit()
            need(done==len(items) and not report['errors'],'phase failed '+label)
            report[label+'_seconds']=time.monotonic()-begin;checkpoint(label)
        pool(regress,a.workers,reg,report['regression'],'regression')
        def play(j):return launch(a,j,a.out/'battles'/name(j))
        smoke=[j for j in jobs if j['seed']==SEEDS[0]]
        rest=[j for j in jobs if j['seed']!=SEEDS[0]]
        pool(smoke,a.workers,play,report['battles'],'smoke')
        # All eight assignments in each context are exercised even when a
        # requested action is unavailable. Never silently replace a cell.
        pool(rest,a.workers,play,report['battles'],'battles')
        need(len(report['battles'])==384,'new battle coverage')
        save(a.out/'paired-summary.json',summary(report['battles']))
        report.update(status='RANGED006_PASS',executed=sum(z['executed'] for z in report['battles']),
                      regression_executed=sum(z['executed'] for z in report['regression']))
        return 0
    except BaseException as e:report['error']=repr(e);raise
    finally:
        report['wall_seconds']=time.monotonic()-start;checkpoint('complete' if report['status']=='RANGED006_PASS' else 'partial')
        print('RANGED006_SUMMARY',report['status'],len(report['regression']),len(report['battles']),flush=True)
if __name__=='__main__':sys.exit(main())
