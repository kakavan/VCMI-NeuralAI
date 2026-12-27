#!/usr/bin/env python3
"""SF-GUARD002: one narrow veto, fresh paired development games."""
import argparse,concurrent.futures as cf,os,subprocess,sys,time
from collections import Counter
from pathlib import Path
import numpy as np
import night056 as N
import snapshot001_worker as W
from safe_mechanics001_worker import first_action
from night056_stats import OLD,cells,summarize
from import_human041 import atomic,encoded,need
from prepare_roots_r1b import load,sha
HERE=Path(__file__).resolve().parent
PRIOR='4513cafd831ad081001807315613e80a896bfa17111d2e9821d9f385ec047cba'
A_SHA='44088b30ae21be4084544f5d3997922e54908b70d6ab6ef295f964b4554b3672'
SEEDS=tuple(range(1000701,1000733))
CELLS=cells(('ranged','safe','mech'))
OLD_CELLS=cells(('ranged','sf','safe'))
MIN_CHANGED_PAIRS=8
def save(p,z):atomic(p,encoded(z))
def prepare(a):
    need(sha(a.previous/'report.json')==PRIOR and sha(a.previous/'fresh-results.json')==A_SHA,'night source pin')
    r=load(a.previous/'report.json');old=load(a.previous/'fresh-results.json')
    need(r['status']=='SFGUARD002_COMPLETE' and r['development_screen'] and len(old)==736,'night A coverage')
    idx={(z['attacker'],z['defender'],z['seed']):z for z in old}
    reg=[]
    for c in OLD_CELLS:
        z=idx[*c,1000301];lane=Path(z['lane']);need(lane.is_relative_to(a.previous),'source lane')
        j=load(lane/'job.json');v=N.validate(lane,j)
        need(v['result_sha256']==z['result_sha256'] and j['step']==1,'source job')
        reg.append(dict(job=dict(j,phase='R',capture=True),expected={k:z[k] for k in N.SAME}))
    template=reg[0]['job'];jobs=[]
    for att,dfn in CELLS:
        j=dict(template,attacker=att,defender=dfn,enabled=[att in ('safe','mech'),dfn in ('safe','mech')],phase='fresh')
        j['action']=first_action(a.runtime,a.weights,j)['chosen']
        for seed in SEEDS:
            # One full graph sample per cell; detailed anchor traces packed
            # separately for every seed, not all raw graph requests.
            jobs.append(dict(j,seed=seed,capture=seed==SEEDS[0]))
    jobs.sort(key=lambda j:(j['seed'],j['attacker'],j['defender']))
    need(len(reg)==23 and len(jobs)==736,'schedule')
    N.seal(a.out/'source-plan.json',reg);N.seal(a.out/'plan.json',jobs)
    return reg,jobs
def launch(a,j):
    lane=a.out/j['phase']/N.name(j)
    if lane.exists():
        if (lane/'receipt-night056.json').exists():return N.validate(lane,j)
        q=a.out/'quarantine'/j['phase'];q.mkdir(parents=True,exist_ok=True)
        lane.rename(q/(lane.name+'-'+str(time.time_ns())))
    lane.mkdir(parents=True);save(lane/'job.json',j)
    cmd=['bwrap','--die-with-parent','--unshare-pid','--unshare-net','--ro-bind','/','/','--dev','/dev','--proc','/proc','--tmpfs','/tmp','--bind',str(lane),str(lane),'--',sys.executable,'-u',str(HERE/'safe_mechanics001_worker.py')]
    for k,v in (('runtime',a.runtime),('weights',a.weights),('out',lane),('job',lane/'job.json')):cmd+=['--'+k,str(v)]
    with (lane/'worker.log').open('wb') as log:
        proc=subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,timeout=1400)
    need(proc.returncode==0,'worker failure '+str(lane))
    z=load(lane/'result.json')
    need(z['status']=='PASS','worker terminal status')
    save(lane/'receipt-night056.json',{f:sha(lane/f) for f in ('result.json','cold-decisions.jsonl','tactic-audit.jsonl','opportunities.json')})
    return N.validate(lane,j)

def reason_counts(rows,side):
    total=Counter()
    for r in rows:
        k=str(side);reasons=r['mechanics_reasons'][k]
        need(all(type(v) is int and v>=0 for v in reasons.values()),'reason count')
        need(sum(reasons.values())==r['mechanics_checks'][k],'reason total')
        need(reasons.get('static_threat_upper_bound_reduction',0)==r['mechanics_vetoes'][k],'veto total')
        total.update(reasons)
    return dict(sorted(total.items()))

def coverage_status(comparisons):
    changed=[c['games_changed'] for c in comparisons]
    if not any(changed):return 'NO_TRIGGER'
    if max(changed)<MIN_CHANGED_PAIRS:return 'INSUFFICIENT_COVERAGE'
    return 'COVERED_EXPLORATORY'

def assess(rows):
    by_h1=summarize(rows,('safe','mech'),SEEDS)
    idx={(r['attacker'],r['defender'],r['seed']):r for r in rows}
    boot=np.random.default_rng(20261227).integers(0,len(SEEDS),(8000,len(SEEDS)))
    comparisons=[]
    for s in (0,1):
        for opp in OLD:
            seat=lambda p:(p,opp) if s==0 else (opp,p)
            a=[idx[*seat('safe'),seed] for seed in SEEDS];b=[idx[*seat('mech'),seed] for seed in SEEDS]
            need(all(x['pre_action_rng']==y['pre_action_rng'] for x,y in zip(a,b)),'matched root RNG')
            eff={}
            for k in ('own_loss','enemy_loss','win','own_shooter_remaining'):
                x=100*np.array([r['metrics'][str(s)][k] for r in a]);y=100*np.array([r['metrics'][str(s)][k] for r in b]);delta=y-x
                ci=np.quantile(delta[boot].mean(1),[.05,.95])
                eff[k]=dict(safe=float(x.mean()),mech=float(y.mean()),mean=float(delta.mean()),lower95=float(ci[0]),upper95=float(ci[1]),pairs=delta.tolist())
            aw=sum(r['metrics'][str(s)]['win'] for r in a);bw=sum(r['metrics'][str(s)]['win'] for r in b)
            nonreg=eff['own_loss']['mean']<=2 and eff['enemy_loss']['mean']>=-2 and bw>=aw-1 and (s==1 or eff['own_shooter_remaining']['mean']>=-5)
            changed=sum(r['mechanics_vetoes'][str(s)]>0 for r in b)
            improved=changed>0 and bw>=aw and eff['enemy_loss']['mean']>=-2 and (
                (eff['own_loss']['mean']<=-2 and eff['own_loss']['upper95']<0) or
                (eff['own_shooter_remaining']['mean']>=3 and eff['own_shooter_remaining']['lower95']>0))
            comparisons.append(dict(side=s,opponent=opp,safe_wins=aw,mech_wins=bw,effects=eff,
                point_nonregression=nonreg,exploratory_improvement=improved,
                mechanics_checks=sum(r['mechanics_checks'][str(s)] for r in b),
                mechanics_vetoes=sum(r['mechanics_vetoes'][str(s)] for r in b),games_changed=changed,
                mechanics_reasons=reason_counts(b,s),coverage_sufficient=changed>=MIN_CHANGED_PAIRS))
    h=next(c for c in by_h1['mech']['contexts'] if c['side']==0 and c['opponent']=='team')['effects']['own_shooter_remaining']
    coverage=coverage_status(comparisons)
    totals=Counter()
    for c in comparisons:totals.update(c['mechanics_reasons'])
    checks=dict(actual_new_veto=any(c['mechanics_vetoes']>0 for c in comparisons),
                sufficient_trigger_coverage=coverage=='COVERED_EXPLORATORY',
                all_contexts_point_nonregression_vs_safe=all(c['point_nonregression'] for c in comparisons),
                anchor_shooters_vs_h1=h['lower95']>=-5,
                exploratory_benefit=any(c['exploratory_improvement'] and c['coverage_sufficient'] for c in comparisons))
    return dict(vs_h1=by_h1,vs_safe=comparisons,development_checks=checks,
                trigger_coverage=coverage,min_changed_pairs_per_context=MIN_CHANGED_PAIRS,
                mechanics_reasons=dict(sorted(totals.items())),
                anchor_shooter_vs_h1=dict(mean_pp=h['mean'],lower95_pp=h['lower95'],required_lower95_pp=-5),
                development_screen=all(checks.values()),scope='exploratory development only; no champion exam or multiple-context superiority claim')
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
                    print('SAFE_MECHANICS001_PROGRESS',phase,len(done),'/',len(items),'errors',len(errs),flush=True)
                    if not stop:
                        for _ in ready:submit()
            save(a.out/(phase+'-results.json'),sorted(done,key=lambda r:(r['seed'],r['attacker'],r['defender'])))
            need(len(done)==len(items) and not errs,'incomplete '+phase)
            return done
        rr=pool([x['job'] for x in reg],'R',{N.name(x['job']):x['expected'] for x in reg})
        pool([j for j in jobs if j['seed']==SEEDS[0]],'smoke')
        rows=pool(jobs,'fresh');s=assess(rows);N.seal(a.out/'paired-summary.json',s)
        report.update(status='SAFE_MECHANICS001_COMPLETE',development_screen=s['development_screen'],development_checks=s['development_checks'],
                      anchor_shooter_vs_h1=s['anchor_shooter_vs_h1'],trigger_coverage=s['trigger_coverage'],
                      mechanics_reasons=s['mechanics_reasons'],min_changed_pairs_per_context=MIN_CHANGED_PAIRS,
                      regressions=len(rr),fresh=len(rows),
                      executed=sum(z['executed'] for z in rows))
        checkpoint('complete');return 0
    except BaseException as e:report['error']=repr(e);checkpoint('partial');raise
if __name__=='__main__':sys.exit(main())
