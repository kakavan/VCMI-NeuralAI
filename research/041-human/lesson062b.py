#!/usr/bin/env python3
"""LESSON062B: paired early target alternatives, fresh source seeds.
Initial-root replay (not seeded midbattle capture); no training or promotion.
"""
import argparse,concurrent.futures as cf,os,subprocess,sys,time,statistics
from pathlib import Path
import night056 as N
import snapshot001_worker as W
from import_human041 import atomic,encoded,need
from prepare_roots_r1b import load,sha
HERE=Path(__file__).resolve().parent
PIN='44088b30ae21be4084544f5d3997922e54908b70d6ab6ef295f964b4554b3672'
SEEDS=tuple(range(1000901,1000933))
REG=(1000301,1000302)
def save(p,z):atomic(p,encoded(z))
def prepare(a):
    need(sha(a.previous/'fresh-results.json')==PIN,'source aggregate pin')
    old=load(a.previous/'fresh-results.json');need(len(old)==736,'source grid')
    idx={z['seed']:z for z in old if z['attacker']=='ranged' and z['defender']=='safe'}
    reg=[];template=None
    for seed in REG:
        z=idx[seed];lane=Path(z['lane']);need(lane.is_relative_to(a.previous),'source lane')
        j=load(lane/'job.json');v=N.validate(lane,j)
        need(v['result_sha256']==z['result_sha256'] and j['step']==1 and j['enabled']==[False,True],'source identity')
        reg.append(dict(j,phase='regression',capture=False,reference=str(lane),reference_sha256=z['result_sha256']))
        template=j
    controls=[dict(template,phase='control',capture=False,seed=s) for s in SEEDS]
    N.seal(a.out/'source-plan.json',reg);N.seal(a.out/'plan.json',controls)
    return reg,controls
def lane(a,j):
    iv=j.get('intervention')
    key=f"s{j['seed']}" + (f"-d{iv['step']:03d}-a{iv['action']}" if iv else '')
    return a.out/j['phase']/key
def launch(a,j):
    out=lane(a,j)
    N.resource(a)
    out.mkdir(parents=True,exist_ok=False);save(out/'job.json',j)
    cmd=['bwrap','--die-with-parent','--unshare-pid','--unshare-net','--ro-bind','/','/','--dev','/dev','--proc','/proc','--tmpfs','/tmp','--bind',str(out),str(out),'--',sys.executable,'-u',str(HERE/'lesson062b_worker.py')]
    for k,v in (('runtime',a.runtime),('weights',a.weights),('out',out),('job',out/'job.json')):cmd+=['--'+k,str(v)]
    with (out/'worker.log').open('wb') as log:
        proc=subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,timeout=1400)
    need(proc.returncode==0,'worker failure '+str(out))
    z=load(out/'result.json')
    need(z['status']=='PASS' and all(z[k]==j[k] for k in ('seed','phase','action','attacker','defender','enabled','contract_sha256')),'result identity')
    need(z['bootstrap_actions']==0 and z['prefix_omitted']==0 and z['snapshot_sha256']==j['root_request_sha256'],'initial restore')
    need(sha(out/'tactic-audit.jsonl')==z['audit_sha256'] and sha(out/('intervention.json' if j.get('intervention') else 'root-options.json'))==z['evidence_sha256'],'evidence')
    return dict(z,lane=str(out),result_sha256=sha(out/'result.json'))
def branch_plan(a,controls):
    jobs=[];roots=[]
    for z in sorted(controls,key=lambda r:r['seed']):
        src=Path(z['lane']);j=load(src/'job.json')
        opts=load(src/'root-options.json');need(len(opts)<=2,'two shooters')
        for r in opts:
            roots.append(dict(r,seed=z['seed'],source=str(src)))
            for x in r['menu']:
                if x['action']==r['baseline']:continue
                iv=dict(step=r['step'],actor=r['actor'],request_sha256=r['request_sha256'],
                        baseline=r['baseline'],action=x['action'],semantics=x['semantics'])
                jobs.append(dict(j,phase='branch',reference=str(src),reference_sha256=z['result_sha256'],intervention=iv))
    N.seal(a.out/'roots.json',roots);N.seal(a.out/'reply-plan.json',jobs)
    return roots,jobs
def summarize(controls,branches):
    idx={z['seed']:z for z in controls};rows=[]
    for z in branches:
        b=idx[z['seed']];i=z['intervention'];need(z['pre_action_rng']==b['pre_action_rng'],'matched source seed')
        x=b['metrics']['1'];y=z['metrics']['1']
        root=next(r for r in load(Path(b['lane'])/'root-options.json') if r['step']==i['step'])
        rows.append(dict(seed=z['seed'],step=i['step'],actor=i['actor'],baseline_target=root['baseline_semantics']['target'],
                         target=i['semantics']['target'],action=i['action'],win_before=x['win'],win_after=y['win'],
                         own_delta_pp=100*(y['own_loss']-x['own_loss']),enemy_delta_pp=100*(y['enemy_loss']-x['enemy_loss'])))
    groups={}
    for r in rows:groups.setdefault((r['actor'],r['baseline_target'],r['target']),[]).append(r)
    summary=[]
    for k,v in sorted(groups.items()):
        summary.append(dict(actor=k[0],baseline_target=k[1],target=k[2],pairs=len(v),
             seeds=[x['seed'] for x in v],wins_before=sum(x['win_before'] for x in v),wins_after=sum(x['win_after'] for x in v),
             own_delta_pp=statistics.mean(x['own_delta_pp'] for x in v),enemy_delta_pp=statistics.mean(x['enemy_delta_pp'] for x in v)))
    return dict(rows=rows,groups=summary,scope='paired across fresh initial seeds; no independent reseed at midbattle root')
def main():
    p=argparse.ArgumentParser()
    for k in ('runtime','weights','previous','out'):p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--workers',type=int,default=12);a=p.parse_args()
    need(1<=a.workers<=min(12,len(os.sched_getaffinity(0))),'worker limit')
    a.out.mkdir(parents=True,exist_ok=False);atomic(a.out/'code-ref.txt',subprocess.check_output(['git','-C',str(HERE),'rev-parse','HEAD']))
    start=time.monotonic();report=dict(status='FAILED_OR_PARTIAL',stage='preflight',training=False,promotion=False,training_labels=0,errors=[],regression=[],control=[],branch=[],repeat=[])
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
                print('LESSON062B_PROGRESS',phase,len(report[phase]),'/',len(jobs),'errors',len(report['errors']),flush=True)
                if not stop:
                    for _ in ready:submit()
        need(len(report[phase])==len(jobs) and not report['errors'],'incomplete '+phase)
    checkpoint('preflight')
    try:
        N.resource(a);W.inputs(a);W.adapted_cold()
        reg,controls=prepare(a);run(reg,'regression');run(controls,'control')
        roots,jobs=branch_plan(a,report['control']);report['planned_branches']=len(jobs)
        need(len(roots)>0 and len(jobs)>0,'no eligible roots')
        run(jobs,'branch')
        # Repeat lowest-ID alternative per shooter in the first two source seeds.
        reps=[]
        for seed in SEEDS[:2]:
            for actor in ('1:1','1:4'):
                eligible=[j for j in jobs if j['seed']==seed and j['intervention']['actor']==actor]
                if eligible:reps.append(dict(min(eligible,key=lambda j:j['intervention']['action']),phase='repeat'))
        N.seal(a.out/'repeat-plan.json',reps);run(reps,'repeat')
        bidx={(z['seed'],z['intervention']['step'],z['intervention']['action']):z for z in report['branch']}
        for z in report['repeat']:
            b=bidx[z['seed'],z['intervention']['step'],z['intervention']['action']]
            need(all(z[k]==b[k] for k in (*N.SAME,'reseed','roll','audit_sha256','evidence_sha256','metrics')),'repeat parity')
        s=summarize(report['control'],report['branch']);save(a.out/'paired-summary.json',s)
        report.update(status='LESSON062B_COMPLETE',source_trajectories=len(controls),roots=len(roots),comparisons=len(jobs),
                      repeat_count=len(reps),scope='fresh seed paired initial replay; not portable seeded midbattle capture')
        checkpoint('complete');return 0
    except BaseException as e:report['error']=repr(e);checkpoint('partial');raise
if __name__=='__main__':sys.exit(main())
