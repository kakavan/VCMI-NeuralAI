#!/usr/bin/env python3
"""FIZMIG057: frozen regressions and fresh full battles, damage validation only."""
import argparse,concurrent.futures as cf,os,subprocess,sys,time
from pathlib import Path
import night056 as N
import snapshot001_worker as W
from night056_worker import first_action
from import_human041 import atomic,encoded,need
from prepare_roots_r1b import load,sha
from fizmig057_damage import summarize
HERE=Path(__file__).resolve().parent
PRIOR='34c3efb0d4372b08bc0a3656795c6918fad707a1b129b09e0e21c568ee5859b0'
A_SHA='4b88e9630b6f9199f38373ecbf6eb5fdb375ec3fa9da0942b3e609d37ad9c6b7'
SEEDS=tuple(range(1000101,1000105))
CELLS=tuple(sorted({(a,b) for p in ('base','raid','ranged','team') for a,b in (('ranged',p),(p,'ranged'))}))
def save(p,z):atomic(p,encoded(z))
def prepare(a):
    need(sha(a.previous/'report.json')==PRIOR and sha(a.previous/'A-results.json')==A_SHA,'NIGHT056 source pins')
    r=load(a.previous/'report.json');old=load(a.previous/'A-results.json')
    need(r['status']=='NIGHT056_COMPLETE' and len(old)==2496,'source completed A grid')
    idx={(z['attacker'],z['defender'],z['seed']):z for z in old}
    reg=[];jobs=[]
    for att,dfn in CELLS:
        z=idx[att,dfn,998101];lane=Path(z['lane'])
        need(lane.is_relative_to(a.previous),'source lane')
        j=load(lane/'job.json');N.validate(lane,j)
        need(sha(lane/'result.json')==z['result_sha256'] and j['step']==1 and not any(j['enabled']),'source control identity')
        reg.append(dict(job=dict(j,phase='regression',capture=False),expected={k:z[k] for k in N.SAME}))
        for seed in SEEDS:jobs.append(dict(j,phase='fresh',seed=seed,capture=False))
    need(len(reg)==7 and len(jobs)==28,'fixed schedule')
    save(a.out/'source-plan.json',reg);save(a.out/'plan.json',jobs)
    return reg,jobs
def launch(a,j):
    lane=a.out/j['phase']/N.name(j);lane.mkdir(parents=True,exist_ok=False);save(lane/'job.json',j)
    cmd=['bwrap','--die-with-parent','--unshare-pid','--unshare-net','--ro-bind','/','/','--dev','/dev','--proc','/proc','--tmpfs','/tmp','--bind',str(lane),str(lane),'--',sys.executable,'-u',str(HERE/'fizmig057_worker.py')]
    for k,v in (('runtime',a.runtime),('weights',a.weights),('out',lane),('job',lane/'job.json')):cmd+=['--'+k,str(v)]
    with (lane/'worker.log').open('wb') as log:proc=subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,timeout=1400)
    need(proc.returncode==0,'worker failed '+str(lane))
    z=load(lane/'result.json')
    need(z['status']=='PASS' and all(z[k]==j[k] for k in ('root_id','seed','action','attacker','defender','enabled','phase','contract_sha256')),'result identity')
    need(z['bootstrap_actions']==0 and z['prefix_omitted']==0 and z['snapshot_sha256']==j['root_request_sha256'],'native restore proof')
    for name,k in (('damage-inputs.jsonl','damage_inputs_sha256'),('damage-checks.json','damage_checks_sha256'),('proof/root-0/suffix-actions.txt','native_log_sha256')):
        need(sha(lane/name)==z[k],'damage evidence hash '+name)
    rows=load(lane/'damage-checks.json')
    need(summarize(rows)==z['damage'] and len(rows)==z['executed'],'damage summary parity')
    return dict(z,lane=str(lane),result_sha256=sha(lane/'result.json'))
def main():
    p=argparse.ArgumentParser()
    for k in ('runtime','weights','previous','out'):p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--workers',type=int,default=12);a=p.parse_args()
    need(1<=a.workers<=min(12,len(os.sched_getaffinity(0))),'worker limit')
    a.out.mkdir(parents=True,exist_ok=False);start=time.monotonic()
    atomic(a.out/'code-ref.txt',subprocess.check_output(['git','-C',str(HERE),'rev-parse','HEAD']))
    report=dict(status='FAILED_OR_PARTIAL',stage='preflight',engine=W.ENGINE,model_sha256=W.B,training=False,promotion=False,
        scope='ordinary single direct melee hit, effective HP loss, B13 only',regression=[],fresh=[],errors=[])
    def checkpoint(stage):
        report['stage']=stage;report['wall_seconds']=time.monotonic()-start;save(a.out/'report.json',report)
    checkpoint('preflight')
    try:
        N.resource(a);W.inputs(a);W.adapted_cold();reg,jobs=prepare(a)
        def pool(items,phase,expected=None):
            begin=time.monotonic();done=report[phase]
            with cf.ThreadPoolExecutor(max_workers=a.workers) as ex:
                it=iter(items);pending={};stop=False
                def submit():
                    try:j=next(it)
                    except StopIteration:return
                    pending[ex.submit(launch,a,j)]=j
                for _ in range(a.workers):submit()
                while pending:
                    ready,_=cf.wait(pending,return_when=cf.FIRST_COMPLETED)
                    for f in ready:
                        j=pending.pop(f)
                        try:
                            z=f.result()
                            if expected is not None:need(all(z[k]==expected[N.name(j)][k] for k in N.SAME),'instrumentation changed battle')
                            done.append(z)
                        except Exception as e:report['errors'].append(dict(job=j,error=repr(e)));stop=True
                    try:N.resource(a)
                    except Exception as e:report['stop_reason']=repr(e);stop=True
                    checkpoint(phase)
                    print('FIZMIG057_PROGRESS',phase,len(done),'/',len(items),'errors',len(report['errors']),flush=True)
                    if not stop:
                        for _ in ready:submit()
            need(len(done)==len(items) and not report['errors'],'incomplete '+phase)
        pool([x['job'] for x in reg],'regression',{N.name(x['job']):x['expected'] for x in reg})
        pool(jobs,'fresh')
        rows=[]
        for z in report['fresh']:
            rows.extend(dict(r,lane=z['lane'],seed=z['seed']) for r in load(Path(z['lane'])/'damage-checks.json'))
        sm=summarize(rows)
        mismatches=[r for r in rows if r['status']=='MISMATCH']
        save(a.out/'damage-summary.json',sm);save(a.out/'mismatches.json',mismatches)
        gate=sm['distinct_positions']>=200 and sm['mismatches']==0 and all(sm[k]>0 for k in ('positive_ad','zero_ad','negative_ad','fixed_raw_damage','lethal_clipped'))
        report.update(status='FIZMIG057_COMPLETE',calculator_screen=gate,damage=sm,
            note='screen is empirical scope only; no universal damage proof, no deployed calculator')
        checkpoint('complete');return 0
    except BaseException as e:report['error']=repr(e);checkpoint('partial');raise
if __name__=='__main__':sys.exit(main())
