#!/usr/bin/env python3
"""SF-GUARD002: one narrow veto, fresh paired development games."""
import argparse,concurrent.futures as cf,os,subprocess,sys,time
from pathlib import Path
import numpy as np
import night056 as N
import snapshot001_worker as W
from sfguard002_worker import first_action
from night056_stats import OLD,cells,summarize
from import_human041 import atomic,encoded,need
from prepare_roots_r1b import load,sha
HERE=Path(__file__).resolve().parent
PRIOR='34c3efb0d4372b08bc0a3656795c6918fad707a1b129b09e0e21c568ee5859b0'
A_SHA='4b88e9630b6f9199f38373ecbf6eb5fdb375ec3fa9da0942b3e609d37ad9c6b7'
SEEDS=tuple(range(1000301,1000333))
CELLS=cells(('ranged','sf','safe'))
OLD_CELLS=cells(('ranged','sf'))
def save(p,z):atomic(p,encoded(z))
def prepare(a):
    need(sha(a.previous/'report.json')==PRIOR and sha(a.previous/'A-results.json')==A_SHA,'night source pin')
    r=load(a.previous/'report.json');old=load(a.previous/'A-results.json')
    need(r['status']=='NIGHT056_COMPLETE' and len(old)==2496,'night A coverage')
    idx={(z['attacker'],z['defender'],z['seed']):z for z in old}
    reg=[]
    for c in OLD_CELLS:
        z=idx[*c,998101];lane=Path(z['lane']);need(lane.is_relative_to(a.previous),'source lane')
        j=load(lane/'job.json');v=N.validate(lane,j)
        need(v['result_sha256']==z['result_sha256'] and j['step']==1,'source job')
        reg.append(dict(job=dict(j,phase='R',capture=True),expected={k:z[k] for k in N.SAME}))
    template=reg[0]['job'];jobs=[]
    for att,dfn in CELLS:
        j=dict(template,attacker=att,defender=dfn,enabled=[att in ('sf','safe'),dfn in ('sf','safe')],phase='fresh')
        j['action']=first_action(a.runtime,a.weights,j)['chosen']
        for seed in SEEDS:
            # One full graph sample per cell; detailed anchor traces packed
            # separately for every seed, not all raw graph requests.
            jobs.append(dict(j,seed=seed,capture=seed==SEEDS[0]))
    jobs.sort(key=lambda j:(j['seed'],j['attacker'],j['defender']))
    need(len(reg)==15 and len(jobs)==736,'schedule')
    N.seal(a.out/'source-plan.json',reg);N.seal(a.out/'plan.json',jobs)
    return reg,jobs
def launch(a,j):
    lane=a.out/j['phase']/N.name(j)
    if lane.exists():
        if (lane/'receipt-night056.json').exists():return N.validate(lane,j)
        q=a.out/'quarantine'/j['phase'];q.mkdir(parents=True,exist_ok=True)
        lane.rename(q/(lane.name+'-'+str(time.time_ns())))
    lane.mkdir(parents=True);save(lane/'job.json',j)
    cmd=['bwrap','--die-with-parent','--unshare-pid','--unshare-net','--ro-bind','/','/','--dev','/dev','--proc','/proc','--tmpfs','/tmp','--bind',str(lane),str(lane),'--',sys.executable,'-u',str(HERE/'sfguard002_worker.py')]
    for k,v in (('runtime',a.runtime),('weights',a.weights),('out',lane),('job',lane/'job.json')):cmd+=['--'+k,str(v)]
    with (lane/'worker.log').open('wb') as log:
        proc=subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,timeout=1400)
    need(proc.returncode==0,'worker failure '+str(lane))
    z=load(lane/'result.json')
    need(z['status']=='PASS','worker terminal status')
    save(lane/'receipt-night056.json',{f:sha(lane/f) for f in ('result.json','cold-decisions.jsonl','tactic-audit.jsonl','opportunities.json')})
    return N.validate(lane,j)

def development_checks(comparisons,by_h1):
    anchor=next(c for c in comparisons if c['side']==0 and c['opponent']=='team')
    e=anchor['effects']['own_shooter_remaining']
    h1=next(c for c in by_h1['safe']['contexts'] if c['side']==0 and c['opponent']=='team')
    h=h1['effects']['own_shooter_remaining']
    checks=dict(veto_observed=anchor['vetoes']>0,
                shooter_gain_vs_sf=e['mean']>=3 and e['lower95']>0,
                shooter_noninferiority_vs_h1=h['lower95']>=-5,
                all_contexts_point_nonregression_vs_sf=all(c['point_nonregression'] for c in comparisons))
    return checks,dict(mean_pp=h['mean'],lower95_pp=h['lower95'],required_lower95_pp=-5)

def assess(rows):
    by_h1=summarize(rows,('sf','safe'),SEEDS)
    idx={(r['attacker'],r['defender'],r['seed']):r for r in rows}
    boot=np.random.default_rng(20261227).integers(0,len(SEEDS),(8000,len(SEEDS)))
    comparisons=[]
    for s in (0,1):
        for opp in OLD:
            seat=lambda p:(p,opp) if s==0 else (opp,p)
            a=[idx[*seat('sf'),seed] for seed in SEEDS];b=[idx[*seat('safe'),seed] for seed in SEEDS]
            need(all(x['pre_action_rng']==y['pre_action_rng'] for x,y in zip(a,b)),'matched root RNG')
            eff={}
            for k in ('own_loss','enemy_loss','win','own_shooter_remaining'):
                x=100*np.array([r['metrics'][str(s)][k] for r in a]);y=100*np.array([r['metrics'][str(s)][k] for r in b]);delta=y-x
                ci=np.quantile(delta[boot].mean(1),[.05,.95])
                eff[k]=dict(sf=float(x.mean()),safe=float(y.mean()),mean=float(delta.mean()),lower95=float(ci[0]),upper95=float(ci[1]),pairs=delta.tolist())
            aw=sum(r['metrics'][str(s)]['win'] for r in a);bw=sum(r['metrics'][str(s)]['win'] for r in b)
            nonreg=eff['own_loss']['mean']<=2 and eff['enemy_loss']['mean']>=-2 and bw>=aw-1 and (s==1 or eff['own_shooter_remaining']['mean']>=-5)
            comparisons.append(dict(side=s,opponent=opp,sf_wins=aw,safe_wins=bw,effects=eff,point_nonregression=nonreg,
                vetoes=sum(r['guard_vetoes'][str(s)] for r in b),games_with_veto=sum(r['guard_vetoes'][str(s)]>0 for r in b)))
    checks,h1_anchor=development_checks(comparisons,by_h1)
    return dict(vs_h1=by_h1,vs_sf=comparisons,development_checks=checks,
                anchor_shooter_vs_h1=h1_anchor,development_screen=all(checks.values()),
                scope='development only; not a new champion exam')
def main():
    p=argparse.ArgumentParser()
    for k in ('runtime','weights','previous','out'):p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--workers',type=int,default=12);a=p.parse_args()
    need(1<=a.workers<=min(12,len(os.sched_getaffinity(0))),'worker limit')
    a.out.mkdir(parents=True,exist_ok=True)
    code=subprocess.check_output(['git','-C',str(HERE),'rev-parse','HEAD']).decode().strip()
    if (a.out/'code-ref.txt').exists():need((a.out/'code-ref.txt').read_text().strip()==code,'code revision')
    else:atomic(a.out/'code-ref.txt',(code+'\n').encode())
    start=time.monotonic();report=dict(status='FAILED_OR_PARTIAL',stage='preflight',engine=W.ENGINE,model_sha256=W.B,training=False,promotion=False,errors=[])
    def checkpoint(stage):
        report.update(stage=stage,wall_seconds=time.monotonic()-start);save(a.out/'report.json',report)
    checkpoint('preflight')
    try:
        N.resource(a);W.inputs(a);W.adapted_cold();reg,jobs=prepare(a)
        def pool(items,phase,expected=None):
            N.resource(a);done=[];stop=False;errs=[]
            with cf.ThreadPoolExecutor(max_workers=a.workers) as ex:
                it=iter(items);pending={}
                def submit():
                    try:j=next(it)
                    except StopIteration:return
                    pending[ex.submit(launch,a,j)]=j
                for _ in range(a.workers):submit()
                while pending:
                    ready,_=cf.wait(pending,return_when=cf.FIRST_COMPLETED)
                    for fut in ready:
                        j=pending.pop(fut)
                        try:
                            z=fut.result()
                            if expected is not None:need(all(z[k]==expected[N.name(j)][k] for k in N.SAME),'old policy regression '+N.name(j))
                            done.append(z)
                        except Exception as e:errs.append(dict(job=j,error=repr(e)));report['errors'].append(errs[-1]);stop=True
                    try:N.resource(a)
                    except Exception as e:report['stop_reason']=repr(e);stop=True
                    report[phase+'_done']=len(done);checkpoint(phase)
                    print('SFGUARD002_PROGRESS',phase,len(done),'/',len(items),'errors',len(errs),flush=True)
                    if not stop:
                        for _ in ready:submit()
            save(a.out/(phase+'-results.json'),sorted(done,key=lambda r:(r['seed'],r['attacker'],r['defender'])))
            need(len(done)==len(items) and not errs,'incomplete '+phase)
            return done
        rr=pool([x['job'] for x in reg],'R',{N.name(x['job']):x['expected'] for x in reg})
        pool([j for j in jobs if j['seed']==SEEDS[0]],'smoke')
        rows=pool(jobs,'fresh');s=assess(rows);N.seal(a.out/'paired-summary.json',s)
        report.update(status='SFGUARD002_COMPLETE',development_screen=s['development_screen'],development_checks=s['development_checks'],
                      anchor_shooter_vs_h1=s['anchor_shooter_vs_h1'],regressions=len(rr),fresh=len(rows),
                      executed=sum(z['executed'] for z in rows))
        checkpoint('complete');return 0
    except BaseException as e:report['error']=repr(e);checkpoint('partial');raise
if __name__=='__main__':sys.exit(main())
