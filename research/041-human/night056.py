#!/usr/bin/env python3
"""NIGHT056: resumable phased tournament. No training or auto-promotion."""
import argparse,concurrent.futures as cf,os,subprocess,sys,time,shutil
from pathlib import Path
import snapshot001 as S
import snapshot001_worker as W
from night056_worker import first_action
from night056_stats import OLD,VARIANTS,A_SEEDS,B_SEEDS,A_CELLS,b_cells,summarize,select
from import_human041 import atomic,encoded,need
from prepare_roots_r1b import load,sha
HERE=Path(__file__).resolve().parent
PRIOR='964373ba1a5d0577996c1c2a17f00102aee776a285558d54221a7242c5903023'
SAME=('executed','decision_sha256','native_sha256','terminal','root_post','pre_action_rng')
GIB=1024**3
DISK_RESERVE=10*GIB
def save(p,z):atomic(p,encoded(z))
def seal(p,z):
    if p.exists():need(load(p)==z,'frozen plan mismatch '+str(p))
    else:save(p,z)
def name(j):
    return f"{j['root_id']}-{j['attacker']}-{j['defender']}-e{int(j['enabled'][0])}{int(j['enabled'][1])}-s{j['seed']}"
def resource(a,measure=False):
    # NIGHT056 deliberately has no per-run size limit and no projected-size
    # admission gate. Do not call S.resources: it enforces a 100 GiB floor.
    need(shutil.disk_usage(a.out).free>=DISK_RESERVE,'disk reserve 10 GiB; stop dispatching')
    avail=int(next(x.split()[1] for x in Path('/proc/meminfo').read_text().splitlines() if x.startswith('MemAvailable:')))
    need(avail>=max(16,3*a.workers)*1024**2,'RAM reserve')
    need(not (a.out/'STOP').exists() and not (a.out.parent/'STOP').exists(),'STOP requested')
    if measure:
        return int(subprocess.check_output(['du','-sb',str(a.out)]).split()[0])
def prepare(a):
    need(sha(a.previous/'report.json')==PRIOR,'HUMAN004 report pin')
    r=load(a.previous/'report.json')
    need(r['status']=='HUMAN004_PASS' and not r['candidate_screen'] and len(r['battles'])==180 and len(r['local'])==96,'prior coverage')
    def job(z):
        lane=Path(z['lane'])
        need(lane.is_relative_to(a.previous) and sha(lane/'result.json')==z['result_sha256'],'source result hash')
        j=load(lane/'job.json')
        need(all(j[k]==z[k] for k in ('root_id','seed','action','attacker','defender','enabled','contract_sha256')),'source job identity')
        return j
    old=[z for z in r['battles'] if z['seed']==997201]+[z for z in r['local'] if z['seed']==997101]
    need(len(old)==27,'old regression count')
    regress=[dict(job=dict(job(z),phase='R',capture=True),expected={k:z[k] for k in SAME}) for z in old]
    template=job(next(z for z in r['battles'] if z['attacker']==z['defender']=='ranged'))
    seal(a.out/'regression-plan.json',regress)
    return regress,template
def schedule(a,template,phase,cells,seeds):
    path=a.out/f'{phase}-plan.json'
    if path.exists():
        jobs=load(path)
        need(len(jobs)==len(cells)*len(seeds) and {(j['attacker'],j['defender'],j['seed']) for j in jobs}=={(*c,k) for c in cells for k in seeds},'frozen schedule')
        return jobs
    jobs=[]
    for att,dfn in cells:
        j=dict(template,attacker=att,defender=dfn,enabled=[att in VARIANTS,dfn in VARIANTS],phase=phase)
        n=first_action(a.runtime,a.weights,j);j['action']=n['chosen']
        for k in seeds:jobs.append(dict(j,seed=k,capture=k==seeds[0]))
    jobs.sort(key=lambda j:(j['seed'],j['attacker'],j['defender']))
    seal(path,jobs);return jobs
def validate(lane,j):
    need(load(lane/'job.json')==j,'job identity')
    receipt=load(lane/'receipt-night056.json')
    need(set(receipt)=={'result.json','cold-decisions.jsonl','tactic-audit.jsonl','opportunities.json'},'receipt schema')
    for f,h in receipt.items():need(sha(lane/f)==h,'receipt hash '+f)
    z=load(lane/'result.json')
    need(z['status']=='PASS' and all(z[k]==j[k] for k in ('root_id','seed','action','attacker','defender','enabled','phase','contract_sha256')),'result identity')
    need(z['bootstrap_actions']==0 and z['prefix_omitted']==j['step']-1 and z['snapshot_sha256']==j['root_request_sha256'],'restore proof')
    need(z['audit_sha256']==receipt['tactic-audit.jsonl'] and z['opportunities_sha256']==receipt['opportunities.json'],'audit proof')
    return dict(z,lane=str(lane),result_sha256=receipt['result.json'])
def launch(a,j):
    lane=a.out/j['phase']/name(j)
    if lane.exists():
        if (lane/'receipt-night056.json').exists():return validate(lane,j)
        q=a.out/'quarantine'/j['phase'];q.mkdir(parents=True,exist_ok=True)
        lane.rename(q/(lane.name+'-'+str(time.time_ns())))
    lane.mkdir(parents=True);save(lane/'job.json',j)
    cmd=['bwrap','--die-with-parent','--unshare-pid','--unshare-net','--ro-bind','/','/','--dev','/dev','--proc','/proc','--tmpfs','/tmp','--bind',str(lane),str(lane),'--',sys.executable,'-u',str(HERE/'night056_worker.py')]
    for k,v in (('runtime',a.runtime),('weights',a.weights),('out',lane),('job',lane/'job.json')):cmd+=['--'+k,str(v)]
    with (lane/'worker.log').open('wb') as log:
        proc=subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,timeout=1400)
    need(proc.returncode==0,'worker failure '+str(lane))
    z=load(lane/'result.json')
    need(z['status']=='PASS','worker terminal status')
    save(lane/'receipt-night056.json',{f:sha(lane/f) for f in ('result.json','cold-decisions.jsonl','tactic-audit.jsonl','opportunities.json')})
    return validate(lane,j)
def main():
    p=argparse.ArgumentParser()
    for k in ('runtime','weights','previous','out'):p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--workers',type=int,default=12);p.add_argument('--pilot-only',action='store_true');a=p.parse_args()
    need(1<=a.workers<=min(12,len(os.sched_getaffinity(0))),'worker limit')
    a.out.mkdir(parents=True,exist_ok=True);start=time.monotonic()
    report=dict(status='FAILED_OR_PARTIAL',training=False,promotion=False,stage='preflight',errors=[],workers=a.workers,
                engine=W.ENGINE,model_sha256=W.B,disk_reserve_bytes=DISK_RESERVE,run_size_cap_bytes=None,
                teacher_stage='deferred_pending_exact_midbattle_plan_memory_restore')
    def checkpoint(stage):report['stage']=stage;report['wall_seconds']=time.monotonic()-start;save(a.out/'report.json',report)
    checkpoint('preflight')
    try:
        resource(a,True);W.inputs(a);W.adapted_cold()
        regress,template=prepare(a)
        def pool(items,phase,expected=None):
            resource(a,True);begin=time.monotonic();done=[];errors=[];stop=False
            with cf.ThreadPoolExecutor(max_workers=a.workers) as ex:
                it=iter(items);pending={}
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
                            if expected is not None:need(all(z[k]==expected[name(j)][k] for k in SAME),'regression mismatch '+name(j))
                            done.append(z)
                        except Exception as e:
                            errors.append(dict(job=j,error=repr(e)))
                            report['errors'].append(errors[-1])
                    # Check actual free space after every completion batch,
                    # before replenishing workers. Already running jobs drain.
                    try:resource(a)
                    except Exception as e:report['stop_reason']=repr(e);stop=True
                    if (len(done)+len(errors))%50<len(ready) or not pending or errors or stop:
                        report['free_bytes']=shutil.disk_usage(a.out).free
                        report[phase+'_done']=len(done);report[phase+'_errors']=len(errors);checkpoint(phase)
                        print('NIGHT056_PROGRESS',phase,len(done),'/',len(items),'errors',len(errors),'elapsed',round(time.monotonic()-begin),
                              'free_GiB',round(report['free_bytes']/GIB,2),'stop',stop,flush=True)
                    counts={}
                    for e in errors:
                        j=e['job'];k=(j['attacker'],j['defender']);counts[k]=counts.get(k,0)+1
                    if errors and (expected is not None or len(errors)>max(1,int(len(items)*.005)) or max(counts.values())>=2):stop=True
                    if (a.out/'STOP').exists() or (a.out.parent/'STOP').exists():stop=True
                    if not stop:
                        for _ in ready:submit()
            # Preserve partial results but never impute a missing or capped battle.
            save(a.out/f'{phase}-results.json',sorted(done,key=lambda z:(z['attacker'],z['defender'],z['seed'],z['root_id'])))
            need(len(done)==len(items) and not errors,'incomplete phase '+phase+'; resume after inspection')
            return done
        rr=pool([x['job'] for x in regress],'R',{name(x['job']):x['expected'] for x in regress})
        report['regressions']=len(rr)
        aj=schedule(a,template,'A',A_CELLS,A_SEEDS)
        pilot=[j for j in aj if j['seed']==A_SEEDS[0]]
        before=resource(a,True);tick=time.monotonic()
        pp=pool(pilot,'pilot-A');after=resource(a,True)
        # Measure actual stored pilot lanes, not merely this invocation's growth.
        # Full-capture pilot is conservative relative to normal compact lanes.
        raw=sum(int(subprocess.check_output(['du','-sb',r['lane']]).split()[0]) for r in pp)
        done_a=sum((a.out/'A'/name(j)/'receipt-night056.json').is_file() for j in aj)
        selection=load(a.out/'selection.json') if (a.out/'selection.json').exists() else None
        b_max=(3952 if selection is None else len(b_cells(selection['candidate']))*len(B_SEEDS) if selection['candidate'] else 0)
        done_b=sum(1 for _ in (a.out/'B').glob('*/receipt-night056.json')) if (a.out/'B').exists() else 0
        projection=raw/len(pilot)*(len(aj)-done_a+max(0,b_max-done_b))
        save(a.out/'pilot-budget.json',dict(games=len(pp),wall_seconds_this_invocation=time.monotonic()-tick,raw_pilot_bytes=raw,raw_growth_this_invocation_bytes=max(0,after-before),
            completed_A=done_a,completed_B=done_b,projected_remaining_raw_bytes=projection,available_bytes=shutil.disk_usage(a.out).free))
        # Advisory only: actual free space controls dispatch, not a possibly
        # pessimistic estimate from the full-capture pilot.
        if projection+DISK_RESERVE>shutil.disk_usage(a.out).free:
            print('NIGHT056_DISK_WARNING projected remaining size may exceed free space; continue until actual reserve',flush=True)
        if a.pilot_only:
            report.update(status='NIGHT056_PILOT_PASS');checkpoint('pilot-complete');return 0
        # The pilot games are part of the fixed A schedule, not extra samples.
        ar=pool(aj,'A')
        sm=summarize(ar,VARIANTS,A_SEEDS);seal(a.out/'A-summary.json',sm)
        win=select(sm);seal(a.out/'selection.json',dict(candidate=win,A_summary_sha256=sha(a.out/'A-summary.json')))
        report['candidate']=win
        if win is None:
            report.update(status='NIGHT056_NO_ELIGIBLE');checkpoint('complete');return 0
        # B is only materialized after selection frozen to disk.
        bj=schedule(a,template,'B',b_cells(win),B_SEEDS)
        pool([j for j in bj if j['seed']==B_SEEDS[0]],'pilot-B')
        br=pool(bj,'B')
        bm=summarize(br,(win,),B_SEEDS,OLD+('sf',) if win!='sf' else OLD,confirm=True)
        seal(a.out/'B-summary.json',bm)
        report.update(status='NIGHT056_COMPLETE',candidate_screen=bm[win]['b_gate'],A_games=len(ar),B_games=len(br),
            executed=sum(z['executed'] for z in ar+br));checkpoint('complete');return 0
    except BaseException as e:report['error']=repr(e);checkpoint('partial');raise
if __name__=='__main__':sys.exit(main())
