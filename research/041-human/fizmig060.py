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
import fizmig058_sequence as Q
import fizmig059_queue as T
import fizmig060_reach as G
HERE=Path(__file__).resolve().parent
PRIOR='fd8c5cf548adbecc7cc5a713fe5649622c55475aa1cc05439a5f4f6a38c585c8'
SEEDS=tuple(range(1000601,1000605))
CELLS=tuple(sorted({(a,b) for p in ('base','raid','ranged','team') for a,b in (('ranged',p),(p,'ranged'))}))
def save(p,z):atomic(p,encoded(z))
def prepare(a):
    need(sha(a.previous/'report.json')==PRIOR,'FIZMIG059 source report pin')
    r=load(a.previous/'report.json')
    need(r['status']=='FIZMIG059_COMPLETE' and r['calculator_screen'] and len(r['regression'])==7 and len(r['fresh'])==28,'source completed grid')
    reg=[];jobs=[];templates={}
    for z in r['fresh']:
        if z['seed']!=1000501:continue
        lane=Path(z['lane'])
        need(lane.is_relative_to(a.previous) and sha(lane/'result.json')==z['result_sha256'],'source lane/result')
        old=load(lane/'result.json');j=load(lane/'job.json')
        need(all(z[k]==v for k,v in old.items()) and all(j[k]==z[k] for k in ('root_id','attacker','defender','seed','action','enabled','contract_sha256')),'source identity')
        need(j['step']==1 and not any(j['enabled']),'source control identity')
        for n,k in (('damage-inputs.jsonl','damage_inputs_sha256'),('damage-checks.json','damage_checks_sha256'),('proof/root-0/suffix-actions.txt','native_log_sha256')):
            need(sha(lane/n)==z[k],'source evidence pin')
        reg.append(dict(job=dict(j,phase='regression',capture=False),expected={k:z[k] for k in N.SAME}))
        templates.setdefault((j['attacker'],j['defender']),j)
    need(set(templates)==set(CELLS),'source cells')
    for cell in CELLS:
        for seed in SEEDS:jobs.append(dict(templates[cell],phase='fresh',seed=seed,capture=False))
    need(len(reg)==7 and len(jobs)==28 and len({N.name(x['job']) for x in reg})==7,'fixed schedule')
    save(a.out/'source-plan.json',reg);save(a.out/'plan.json',jobs)
    return reg,jobs
def launch(a,j):
    lane=a.out/j['phase']/N.name(j);lane.mkdir(parents=True,exist_ok=False);save(lane/'job.json',j)
    cmd=['bwrap','--die-with-parent','--unshare-pid','--unshare-net','--ro-bind','/','/','--dev','/dev','--proc','/proc','--tmpfs','/tmp','--bind',str(lane),str(lane),'--',sys.executable,'-u',str(HERE/'fizmig060_worker.py')]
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
    sr=load(lane/'sequence-checks.json')
    need(sha(lane/'sequence-checks.json')==z['sequence_checks_sha256'] and Q.summary(sr)==z['sequence'] and len(sr)==z['executed'],'sequence evidence parity')
    qr=load(lane/'queue-checks.json')
    need(sha(lane/'queue-checks.json')==z['queue_checks_sha256'] and T.summary(qr)==z['queue'] and len(qr)==z['executed'],'queue evidence parity')
    gr=load(lane/'reach-checks.json')
    need(sha(lane/'reach-checks.json')==z['reach_checks_sha256'] and G.summary(gr)==z['reach'] and len(gr)==z['executed'],'reach evidence parity')
    return dict(z,lane=str(lane),result_sha256=sha(lane/'result.json'))
def main():
    p=argparse.ArgumentParser()
    for k in ('runtime','weights','previous','out'):p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--workers',type=int,default=12);a=p.parse_args()
    need(1<=a.workers<=min(12,len(os.sched_getaffinity(0))),'worker limit')
    a.out.mkdir(parents=True,exist_ok=False);start=time.monotonic()
    atomic(a.out/'code-ref.txt',subprocess.check_output(['git','-C',str(HERE),'rev-parse','HEAD']))
    report=dict(status='FAILED_OR_PARTIAL',stage='preflight',engine=W.ENGINE,model_sha256=W.B,training=False,promotion=False,
        scope='static MOVE and MELEE endpoint sets in empty-terrain B13',regression=[],fresh=[],errors=[])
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
                    print('FIZMIG060_PROGRESS',phase,len(done),'/',len(items),'errors',len(report['errors']),flush=True)
                    if not stop:
                        for _ in ready:submit()
            need(len(done)==len(items) and not report['errors'],'incomplete '+phase)
        pool([x['job'] for x in reg],'regression',{N.name(x['job']):x['expected'] for x in reg})
        pool(jobs,'fresh')
        old_rows=[x for z in report['regression'] for x in load(Path(z['lane'])/'reach-checks.json')]
        rows=[dict(x,lane=z['lane'],seed=z['seed']) for z in report['fresh'] for x in load(Path(z['lane'])/'reach-checks.json')]
        old_sm=G.summary(old_rows);sm=G.summary(rows)
        mechanics_ok=all(z['damage']['mismatches']==0 and z['sequence']['mismatch']==0 and z['queue']['mismatch']==0 for z in report['regression']+report['fresh'])
        checks=dict(known_accuracy=old_sm['observations']>0 and old_sm['mismatch']==0,
                    fresh_accuracy=sm['observations']>0 and sm['mismatch']==0,previous_mechanics_accuracy=mechanics_ok,
                    coverage=sm['distinct_positions']>=200 and set(sm['creatures'])==G.CREATURES and all(sm[k]>0 for k in ('flyers','ground','wide','single','native_move','native_melee')) and set(sm['sides'])=={'0','1'})
        save(a.out/'reach-summary.json',sm);save(a.out/'regression-reach-summary.json',old_sm)
        save(a.out/'mismatches.json',[x for x in old_rows+rows if x['status']=='MISMATCH'])
        report.update(status='FIZMIG060_COMPLETE',calculator_screen=all(checks.values()),checks=checks,
                      reach=sm,regression_reach=old_sm,note='current observed actor, static occupancy, empty-terrain B13 only; not guaranteed future reach')
        checkpoint('complete');return 0
    except BaseException as e:report['error']=repr(e);checkpoint('partial');raise
if __name__=='__main__':sys.exit(main())
