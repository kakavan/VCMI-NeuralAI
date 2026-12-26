#!/usr/bin/env python3
"""HUMAN004 / H2.1: regression, local development pilot, fresh full battles."""
import argparse,concurrent.futures as cf,os,subprocess,sys,time
from pathlib import Path
import snapshot001 as S
import snapshot001_worker as W
from human004_worker import first_action
from human004_stats import ROOTS,ROOT_SEEDS,BATTLE_SEEDS,CELLS,summary
from human004_policy import OLD
from import_human041 import atomic,encoded,need,digest
from prepare_roots_r1b import load,sha
HERE=Path(__file__).resolve().parent
R004='7d995ac51b975e7047732e5fc87611deac8989c0d01b4626d1c84e7eed244429'
H003='d58df48bb4bbd358e34eb1fdeebf5226627d94b0f5ddb5efb62fb68d07c09b94'
SAME=('executed','decision_sha256','native_sha256','terminal','root_post','pre_action_rng')
def save(p,z):atomic(p,encoded(z))
def prepare(a):
    need(sha(a.ranged/'report.json')==R004 and sha(a.human/'report.json')==H003,'approved source reports')
    r=load(a.ranged/'report.json');h=load(a.human/'report.json')
    need(r['status']=='RANGED004_PASS' and len(r['battles'])==256 and h['status']=='HUMAN003_PASS' and len(h['battles'])==328,'approved source coverage')
    def job(z,root):
        lane=root/z['lane'];need(lane.is_relative_to(root) and sha(lane/'result.json')==z['result_sha256'],'source result hash')
        j=load(lane/'job.json')
        need(all(j[k]==z[k] for k in ('root_id','seed','action','contract_sha256')),'source job identity')
        return j
    oldcells=sorted({(x,y) for x,y in CELLS if 'h2' not in (x,y)})
    idx={(z['attacker'],z['defender'],z['seed']):z for z in r['battles']}
    regress=[]
    for c in oldcells:
        z=idx[*c,993101];j=job(z,a.ranged)
        regress.append((dict(j,enabled=[False,False],phase='regression'),z))
    template=regress[0][0];full=[];initial=[]
    for att,dfn in CELLS:
        j=dict(template,attacker=att,defender=dfn,enabled=[att=='h2',dfn=='h2'],phase='full')
        n=first_action(a.runtime,a.weights,j);j['action']=n['chosen'];initial.append(dict(attacker=att,defender=dfn,note=n))
        for seed in BATTLE_SEEDS:full.append(dict(j,seed=seed))
    local=[]
    for k in ROOTS:
        z=next(z for z in h['battles'] if z['root_id']==k and z['seed']==996101 and z['continuation']=='natural' and 'greedy' in z['roles'])
        j=job(z,a.human)
        # HUMAN003 natural root action was frozen greedy and continuation
        # was base vs restored RANGED. Reproduce the same policy with module off.
        common={v:j[v] for v in ('root_id','step','package','contract','contract_sha256','root_request_sha256','policy','defender_memory')}
        common.update(attacker='base',defender='ranged')
        off=dict(common,enabled=[False,False],phase='root-regression',seed=z['seed'],action=z['action'])
        regress.append((off,z))
        for enabled in (False,True):
            q=dict(common,enabled=[enabled,False],phase='local')
            n=first_action(a.runtime,a.weights,q);q['action']=n['chosen'];initial.append(dict(root_id=k,enabled=enabled,note=n))
            for seed in ROOT_SEEDS:local.append(dict(q,seed=seed))
    need(len(regress)==13 and len(local)==96 and len(full)==180,'fixed schedule')
    save(a.out/'initial-policy.json',initial);save(a.out/'source-plan.json',[dict(job=j,expected={k:b[k] for k in SAME}) for j,b in regress]);save(a.out/'plan.json',local+full)
    return regress,local,full
def name(j):
    return f"{j['root_id']}-{j['attacker']}-{j['defender']}-e{int(j['enabled'][0])}{int(j['enabled'][1])}-s{j['seed']}"
def launch(a,j):
    lane=a.out/j['phase']/name(j);lane.mkdir(parents=True,exist_ok=False);save(lane/'job.json',j)
    cmd=['bwrap','--die-with-parent','--unshare-pid','--unshare-net','--ro-bind','/','/','--dev','/dev','--proc','/proc','--tmpfs','/tmp','--bind',str(lane),str(lane),'--',sys.executable,'-u',str(HERE/'human004_worker.py')]
    for k,v in (('runtime',a.runtime),('weights',a.weights),('out',lane),('job',lane/'job.json')):cmd+=['--'+k,str(v)]
    start=time.monotonic()
    with (lane/'worker.log').open('wb') as log:proc=subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,timeout=1400)
    need(proc.returncode==0,'HUMAN004 worker '+str(lane))
    z=load(lane/'result.json')
    need(z['status']=='PASS' and all(z[k]==j[k] for k in ('root_id','seed','action','attacker','defender','enabled','phase','contract_sha256')),'result identity')
    need(z['bootstrap_actions']==0 and z['prefix_omitted']==j['step']-1 and z['snapshot_sha256']==j['root_request_sha256'],'restore proof')
    return dict(z,lane=str(lane),result_sha256=sha(lane/'result.json'),process_wall_seconds=time.monotonic()-start)
def main():
    p=argparse.ArgumentParser()
    for k in ('runtime','weights','ranged','human','out'):p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--workers',type=int,default=12);a=p.parse_args()
    need(1<=a.workers<=min(12,len(os.sched_getaffinity(0))),'worker limit')
    a.out.mkdir(parents=True,exist_ok=False)
    report=dict(status='FAILED_OR_PARTIAL',stage='preflight',training=False,training_labels=0,promotion=False,
        engine=W.ENGINE,model_sha256=W.B,workers=a.workers,root_seeds=ROOT_SEEDS,battle_seeds=BATTLE_SEEDS,regression=[],local=[],battles=[],errors=[])
    start=time.monotonic()
    def checkpoint(stage):report['stage']=stage;save(a.out/'report.json',report)
    checkpoint('preflight')
    try:
        S.resources(a);W.inputs(a);W.adapted_cold()
        regress,local,full=prepare(a)
        def reg(item):
            j,b=item;z=launch(a,j)
            need(all(z[k]==b[k] for k in SAME),'old decision/native/terminal parity '+name(j))
            return z
        def pool(items,fn,dest,label):
            S.resources(a);begin=time.monotonic();done=0
            with cf.ThreadPoolExecutor(max_workers=a.workers) as ex:
                it=iter(items);pending={}
                def submit():
                    try:item=next(it)
                    except StopIteration:return
                    pending[ex.submit(fn,item)]=item
                for _ in range(a.workers):submit()
                while pending:
                    ready,_=cf.wait(pending,return_when=cf.FIRST_COMPLETED)
                    for f in ready:
                        item=pending.pop(f)
                        try:dest.append(f.result());done+=1
                        except Exception as e:report['errors'].append(dict(item=item[0] if label=='regression' else item,error=repr(e)))
                    checkpoint(label)
                    print('HUMAN004_PROGRESS',label,done,'/',len(items),'errors',len(report['errors']),
                          'ETA_s',round((time.monotonic()-begin)/max(1,done)*(len(items)-done),1),flush=True)
                    if not report['errors']:
                        for _ in ready:submit()
            need(done==len(items) and not report['errors'],'phase failed '+label)
        pool(regress,reg,report['regression'],'regression')
        def play(j):return launch(a,j)
        pool([j for j in local if j['seed']==ROOT_SEEDS[0]],play,report['local'],'local-smoke')
        pool([j for j in local if j['seed']!=ROOT_SEEDS[0]],play,report['local'],'local')
        pool([j for j in full if j['seed']==BATTLE_SEEDS[0]],play,report['battles'],'full-smoke')
        pool([j for j in full if j['seed']!=BATTLE_SEEDS[0]],play,report['battles'],'full')
        s=summary(report['local'],report['battles']);save(a.out/'paired-summary.json',s)
        report.update(status='HUMAN004_PASS',candidate_screen=s['candidate_screen'],executed=sum(z['executed'] for z in report['local']+report['battles']))
        return 0
    except BaseException as e:report['error']=repr(e);raise
    finally:
        report['wall_seconds']=time.monotonic()-start;checkpoint('complete' if report['status']=='HUMAN004_PASS' else 'partial')
        print('HUMAN004_SUMMARY',report['status'],len(report['regression']),len(report['local']),len(report['battles']),flush=True)
if __name__=='__main__':sys.exit(main())
