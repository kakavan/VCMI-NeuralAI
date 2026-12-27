#!/usr/bin/env python3
"""SAFE-SHOT002: condition on observed enemy first-round shooter pressure."""
import argparse,concurrent.futures as cf,os,subprocess,sys,time,statistics
import numpy as np
from sfguard002_worker import first_action
from pathlib import Path
import night056 as N
import snapshot001_worker as W
from import_human041 import atomic,encoded,need
from prepare_roots_r1b import load,sha
HERE=Path(__file__).resolve().parent
PIN='e9c41553d877ef744d0cd65966fbb6dbe87dd2b4b8df58d3d0be4fea9558bb2d'
SEEDS=tuple(range(1001201,1001233))
REG=(1001101,1001102)
OPPONENTS=('base','raid','ranged','team')
def save(p,z):atomic(p,encoded(z))
def prepare(a):
    need(sha(a.previous/'report.json')==PIN,'SAFE-SHOT001 report pin')
    r=load(a.previous/'report.json')
    need(r['status']=='SAFE_SHOT001_COMPLETE' and len(r['fresh'])==256 and not r['development_screen'],'source gate')
    idx={(z['attacker'],z['seed'],z['candidate']):z for z in r['fresh']}
    need(len(idx)==256,'source grid')
    reg=[];jobs=[]
    for opp in OPPONENTS:
        template=None
        for seed in REG:
            for candidate in (False,True):
                # Engineering expectations only, NOT policy inputs.
                old_candidate=candidate and opp in ('ranged','team')
                z=idx[opp,seed,old_candidate]
                lane=Path(z['lane'])
                need(lane.is_relative_to(a.previous) and sha(lane/'result.json')==z['result_sha256'],'source result')
                j=load(lane/'job.json')
                need(j['step']==1 and j['enabled']==[False,True] and j['attacker']==opp and j['defender']=='safe','source root')
                template=j
                reg.append(dict(job=dict(j,phase='regression',candidate=candidate),expected={k:z[k] for k in (*N.SAME,'audit_sha256','evidence_sha256','metrics','reseed','roll','intervention')}))
        for seed in SEEDS:
            for candidate in (False,True):jobs.append(dict(template,phase='fresh',seed=seed,candidate=candidate))
    need(len(reg)==16 and len(jobs)==256,'schedule')
    N.seal(a.out/'source-plan.json',reg);N.seal(a.out/'plan.json',jobs)
    return reg,jobs
def lane(a,j):
    return a.out/j['phase']/f"{j['attacker']}-s{j['seed']}-c{int(j['candidate'])}"
def launch(a,j):
    out=lane(a,j)
    N.resource(a)
    out.mkdir(parents=True,exist_ok=False);save(out/'job.json',j)
    cmd=['bwrap','--die-with-parent','--unshare-pid','--unshare-net','--ro-bind','/','/','--dev','/dev','--proc','/proc','--tmpfs','/tmp','--bind',str(out),str(out),'--',sys.executable,'-u',str(HERE/'safe_shot002_worker.py')]
    for k,v in (('runtime',a.runtime),('weights',a.weights),('out',out),('job',out/'job.json')):cmd+=['--'+k,str(v)]
    with (out/'worker.log').open('wb') as log:
        proc=subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,timeout=1400)
    need(proc.returncode==0,'worker failure '+str(out))
    z=load(out/'result.json')
    need(z['status']=='PASS' and all(z[k]==j[k] for k in ('seed','phase','action','attacker','defender','enabled','contract_sha256','candidate')),'result identity')
    need(z['bootstrap_actions']==0 and z['prefix_omitted']==0 and z['snapshot_sha256']==j['root_request_sha256'],'initial restore')
    need(sha(out/'tactic-audit.jsonl')==z['audit_sha256'] and sha(out/('intervention.json' if z['intervention'] else 'root-options.json'))==z['evidence_sha256'],'evidence')
    return dict(z,lane=str(out),result_sha256=sha(out/'result.json'))
def summarize(rows):
    idx={(z['attacker'],z['seed'],z['candidate']):z for z in rows}
    need(len(idx)==len(rows)==len(OPPONENTS)*len(SEEDS)*2,'grid')
    boot=np.random.default_rng(20261227).integers(0,len(SEEDS),(8000,len(SEEDS)))
    comparisons=[]
    for opp in OPPONENTS:
        a=[idx[opp,s,False] for s in SEEDS];b=[idx[opp,s,True] for s in SEEDS]
        need(all(x['pre_action_rng']==y['pre_action_rng'] for x,y in zip(a,b)),'matched root RNG')
        eff={}
        for k in ('own_loss','enemy_loss','win','own_shooter_remaining'):
            x=100*np.array([r['metrics']['1'][k] for r in a]);y=100*np.array([r['metrics']['1'][k] for r in b]);delta=y-x
            ci=np.quantile(delta[boot].mean(1),[.05,.95])
            eff[k]=dict(safe=float(x.mean()),candidate=float(y.mean()),mean=float(delta.mean()),lower95=float(ci[0]),upper95=float(ci[1]),pairs=delta.tolist())
        aw=sum(r['metrics']['1']['win'] for r in a);bw=sum(r['metrics']['1']['win'] for r in b)
        triggers=sum(r['intervention'] is not None for r in b)
        for x,y in zip(a,b):
            need(x['intervention'] is None,'control intervention')
            if y['intervention'] is None:need(all(x[k]==y[k] for k in N.SAME),'no-trigger parity')
            else:
                iv=y['intervention'];need(iv['actor']=='1:1' and iv['semantics']['target']=='0:1' and y['pressure_gate']['pressure'],'rule identity')
        nonreg=eff['own_loss']['mean']<=2 and eff['enemy_loss']['mean']>=-2 and bw>=aw-1 and eff['own_shooter_remaining']['mean']>=-5
        comparisons.append(dict(opponent=opp,safe_wins=aw,candidate_wins=bw,triggers=triggers,pressure_observed=sum(r['pressure_gate'] is not None and r['pressure_gate']['pressure'] for r in b),effects=eff,point_nonregression=nonreg))
    anchor=next(x for x in comparisons if x['opponent']=='ranged')
    e=anchor['effects'];checks=dict(anchor_coverage=anchor['triggers']>=8,
        anchor_win_gain=e['win']['lower95']>0,anchor_own_loss_gain=e['own_loss']['mean']<=-2 and e['own_loss']['upper95']<0,
        all_four_point_nonregression=all(c['point_nonregression'] for c in comparisons))
    return dict(comparisons=comparisons,checks=checks,development_screen=all(checks.values()),
                scope='defender-only development; no champion exam')
def main():
    p=argparse.ArgumentParser()
    for k in ('runtime','weights','previous','out'):p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--workers',type=int,default=12);a=p.parse_args()
    need(1<=a.workers<=min(12,len(os.sched_getaffinity(0))),'worker limit')
    a.out.mkdir(parents=True,exist_ok=False);atomic(a.out/'code-ref.txt',subprocess.check_output(['git','-C',str(HERE),'rev-parse','HEAD']))
    start=time.monotonic();report=dict(status='FAILED_OR_PARTIAL',stage='preflight',training=False,promotion=False,training_labels=0,errors=[],regression=[],fresh=[],repeat=[])
    def checkpoint(stage):
        report.update(stage=stage,wall_seconds=time.monotonic()-start);save(a.out/'report.json',report)
    def run(jobs,phase):
        checkpoint(phase)
        with cf.ThreadPoolExecutor(max_workers=a.workers) as ex:
            it=iter(jobs);pending={};stop=False
            def submit():
                try:j=next(it)
                except StopIteration:return
                pending[ex.submit(launch,a,j)]=j
            for _ in range(a.workers):submit()
            while pending:
                ready,_=cf.wait(pending,return_when=cf.FIRST_COMPLETED)
                for fut in ready:
                    j=pending.pop(fut)
                    try:report[phase].append(fut.result())
                    except Exception as e:report['errors'].append(dict(job=j,error=repr(e)));stop=True
                try:N.resource(a)
                except Exception as e:report['stop_reason']=repr(e);stop=True
                checkpoint(phase)
                print('SAFE_SHOT002_PROGRESS',phase,len(report[phase]),'/',len(jobs),'errors',len(report['errors']),flush=True)
                if not stop:
                    for _ in ready:submit()
        need(len(report[phase])==len(jobs) and not report['errors'],'incomplete '+phase)
    checkpoint('preflight')
    try:
        N.resource(a);W.inputs(a);W.adapted_cold()
        reg,jobs=prepare(a);run([x['job'] for x in reg],'regression')
        expected={(x['job']['attacker'],x['job']['seed'],x['job']['candidate']):x['expected'] for x in reg}
        for z in report['regression']:
            need(all(z[k]==v for k,v in expected[z['attacker'],z['seed'],z['candidate']].items()),'source regression')
        run(jobs,'fresh')
        reps=[dict(j,phase='repeat') for j in jobs if j['seed']==SEEDS[0] and j['candidate']]
        N.seal(a.out/'repeat-plan.json',reps);run(reps,'repeat')
        bidx={(z['attacker'],z['seed'],z['candidate']):z for z in report['fresh']}
        for z in report['repeat']:
            b=bidx[z['attacker'],z['seed'],z['candidate']]
            need(all(z[k]==b[k] for k in (*N.SAME,'reseed','roll','audit_sha256','evidence_sha256','metrics','intervention','pressure_gate')),'repeat parity')
        # All first changed steps must have exactly the same prefix as the
        # corresponding SAFE control, independent of source reference notes.
        for opp in OPPONENTS:
            for seed in SEEDS:
                x=bidx[opp,seed,False];y=bidx[opp,seed,True]
                if y['intervention'] is not None:
                    iv=y['intervention'];i=iv['step']-1
                    notes=lambda z:[__import__('json').loads(l) for l in (Path(z['lane'])/'tactic-audit.jsonl').read_text().splitlines()]
                    a0=notes(x);b0=notes(y)
                    need(a0[:i]==b0[:i] and a0[i]['chosen']==iv['baseline'] and b0[i]['chosen']==iv['action'] and a0[i]['request_sha256']==iv['request_sha256'],'fresh exact prefix')
        s=summarize(report['fresh']);save(a.out/'paired-summary.json',s)
        report.update(status='SAFE_SHOT002_COMPLETE',development_screen=s['development_screen'],checks=s['checks'],
                      scope='defender-only development; no champion exam')
        checkpoint('complete');return 0
    except BaseException as e:report['error']=repr(e);checkpoint('partial');raise
if __name__=='__main__':sys.exit(main())
