#!/usr/bin/env python3
"""One generation: play, compare, persist, learn, evaluate."""
import argparse,concurrent.futures as cf,os,subprocess,sys,time,json
from pathlib import Path
import numpy as np
import night056 as N
import snapshot001_worker as W
from sfguard002_worker import first_action
from import_human041 import atomic,encoded,need
from prepare_roots_r1b import load,sha
from experience001_core import database,append_pair,load_pairs,empty,fit,UTILITY,digest
HERE=Path(__file__).resolve().parent
PIN='44088b30ae21be4084544f5d3997922e54908b70d6ab6ef295f964b4554b3672'
SHOT_PIN='1ee72d26b95afdb949ee90dc1b969e544d2c13f75ef60b13c7d2fc849d7c5199'
OPPONENTS=('base','raid','ranged','team')
CELLS=tuple((('safe',opp,0) if s==0 else (opp,'safe',1)) for s in (0,1) for opp in OPPONENTS)
def save(p,z):atomic(p,encoded(z))
def prepare(a):
    need(sha(a.previous/'fresh-results.json')==PIN,'initial root source pin')
    old=load(a.previous/'fresh-results.json');need(len(old)==736,'initial source grid')
    idx={(z['attacker'],z['defender'],z['seed']):z for z in old}
    need(sha(a.shot/'report.json')==SHOT_PIN,'SHOT002 source pin')
    shot=load(a.shot/'report.json');need(shot['status']=='SAFE_SHOT002_COMPLETE' and shot['development_screen'],'SHOT002 gate')
    sx={(z['attacker'],z['seed'],z['candidate']):z for z in shot['fresh']}
    templates=[];regs=[]
    for att,dfn,s in CELLS:
        z=idx[att,dfn,1000301];lane=Path(z['lane'])
        need(lane.is_relative_to(a.previous) and sha(lane/'result.json')==z['result_sha256'],'source template')
        j={k:v for k,v in load(lane/'job.json').items() if k not in ('reference','reference_sha256','intervention')}
        need(j['step']==1 and j['enabled']==[s==0,s==1],'source role')
        j=dict(j,focal=s,capture=False)
        need(first_action(a.runtime,a.weights,j)['chosen']==j['action'],'source first action')
        templates.append(j)
        zz=z if s==0 else sx[att,1001201,True]
        zzlane=Path(zz['lane'])
        need(zzlane.is_relative_to(a.previous if s==0 else a.shot) and sha(zzlane/'result.json')==zz['result_sha256'],'anchor regression source')
        regs.append((j,zz))
    return templates,regs
def job(template,phase,seed,model,collect=False,forced=None,tag=''):
    j=dict(template,phase=phase,seed=seed,model=str(model),model_sha256=sha(model),collect=collect,forced=forced)
    j['id']=f"{phase}-{j['attacker']}-{j['defender']}-s{seed}"+tag
    return j
def launch(a,j):
    N.resource(a);out=a.out/j['phase']/j['id'];out.mkdir(parents=True,exist_ok=False);save(out/'job.json',j)
    cmd=['bwrap','--die-with-parent','--unshare-pid','--unshare-net','--ro-bind','/','/','--dev','/dev','--proc','/proc','--tmpfs','/tmp','--bind',str(out),str(out),'--',sys.executable,'-u',str(HERE/'experience001_worker.py')]
    for k,v in (('runtime',a.runtime),('weights',a.weights),('out',out),('job',out/'job.json')):cmd+=['--'+k,str(v)]
    with (out/'worker.log').open('wb') as log:
        proc=subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,timeout=1400)
    need(proc.returncode==0,'worker failure '+str(out))
    z=load(out/'result.json')
    need(z['status']=='PASS' and all(z[k]==j[k] for k in ('seed','phase','action','attacker','defender','focal','contract_sha256','model_sha256','forced')),'result identity')
    need(z['bootstrap_actions']==0 and z['prefix_omitted']==0 and z['snapshot_sha256']==j['root_request_sha256'],'initial restore')
    for file,k in (('tactic-audit.jsonl','audit_sha256'),('learning-menu.json','menu_sha256'),('learning-changes.json','changes_sha256')):
        need(sha(out/file)==z[k],'evidence hash '+file)
    return dict(z,id=j['id'],lane=str(out),result_sha256=sha(out/'result.json'))
def notes(z):
    p=Path(z['lane'])/'tactic-audit.jsonl';need(sha(p)==z['audit_sha256'],'trace pin')
    return [json.loads(l) for l in p.read_text().splitlines()]
def branch_plan(controls,inc):
    jobs=[];roots={}
    for z in sorted(controls,key=lambda x:x['id']):
        src=Path(z['lane']);j=load(src/'job.json');rr=load(src/'learning-menu.json')
        # Outcome-independent root sampling throughout the battle.
        rr=sorted(rr,key=lambda r:digest([z['id'],r['request_sha256'],r['step']]))[:2]
        for r in rr:
            rid=z['id']+'-d'+str(r['step']);roots[rid]=dict(r,source=z['id'])
            aids=[int(k) for k in r['features'] if int(k)!=r['chosen']]
            aids=sorted(aids,key=lambda x:digest([rid,x]))[:3]
            for aid in aids:
                iv=dict(step=r['step'],request_sha256=r['request_sha256'],baseline=r['chosen'],action=aid)
                q=job(j,'branch',z['seed'],inc,forced=iv,tag=f"-d{r['step']}-a{aid}")
                q.update(source=z['id'],experience_root=rid);jobs.append(q)
    return roots,jobs
def pairs(controls,roots,jobs,branches,generation,incsha):
    idx={z['id']:z for z in controls};ji={j['id']:j for j in jobs};out=[];cache={}
    for z in branches:
        j=ji[z['id']];b=idx[j['source']];r=roots[j['experience_root']];v=j['forced'];i=v['step']-1
        if b['id'] not in cache:cache[b['id']]=notes(b)
        aa=cache[b['id']];bb=notes(z)
        need(z['pre_action_rng']==b['pre_action_rng'] and aa[:i]==bb[:i] and aa[i]['chosen']==v['baseline'] and bb[i]['chosen']==v['action'] and bb[i]['request_sha256']==v['request_sha256'],'matched exact prefix')
        s=str(z['focal']);x=b['metrics'][s];y=z['metrics'][s]
        out.append(dict(id=digest([generation,z['id']]),group=f"{generation}:{z['seed']}",incumbent=incsha,
            root=j['experience_root'],baseline=r['features'][str(v['baseline'])],alternative=r['features'][str(v['action'])],
            delta=[float(y['win']-x['win']),float(x['own_loss']-y['own_loss']),float(y['enemy_loss']-x['enemy_loss'])],
            control=b['id'],branch=z['id'],control_sha256=b['result_sha256'],branch_sha256=z['result_sha256']))
    return out
def evaluate(rows,seeds,incsha,newsha,generation):
    idx={(z['attacker'],z['defender'],z['seed'],z['model_sha256']):z for z in rows}
    need(len(idx)==len(rows)==len(CELLS)*len(seeds)*2,'evaluation grid')
    ctx=[];utility=[];changed=0
    for att,dfn,s in CELLS:
        dd=[];wins0=wins1=0;changes=0
        for seed in seeds:
            a=idx[att,dfn,seed,incsha];b=idx[att,dfn,seed,newsha]
            need(a['pre_action_rng']==b['pre_action_rng'],'evaluation matched RNG')
            x=a['metrics'][str(s)];y=b['metrics'][str(s)]
            v=[y['win']-x['win'],x['own_loss']-y['own_loss'],y['enemy_loss']-x['enemy_loss'],y['own_shooter_remaining']-x['own_shooter_remaining']]
            dd.append(v);wins0+=x['win'];wins1+=y['win']
            if a['decision_sha256']!=b['decision_sha256']:
                changes+=1
                aa,bb=notes(a),notes(b)
                k=next((i for i,(l,r) in enumerate(zip(aa,bb)) if l!=r),None)
                need(k is not None and aa[k]['request_sha256']==bb[k]['request_sha256'],'first divergence root')
            else:need(all(a[k]==b[k] for k in N.SAME),'unchanged native parity')
        d=np.array(dd,float);m=d.mean(0);utility.append(d[:,:3]@UTILITY);changed+=changes
        ctx.append(dict(side=s,opponent=dfn if s==0 else att,wins_before=wins0,wins_after=wins1,changed=changes,
            own_loss_delta_pp=-100*float(m[1]),enemy_loss_delta_pp=100*float(m[2]),shooter_delta_pp=100*float(m[3]),
            deltas=d.tolist(),nonregression=bool(m[1]>=-.02-1e-12 and m[2]>=-.02-1e-12 and wins1>=wins0-1 and m[3]>=-.05-1e-12)))
    # Bootstrap source seed groups, preserving correlation across opponents.
    u=np.array(utility).mean(0);boot=np.random.default_rng(20261227+generation).integers(0,len(seeds),(8000,len(seeds)))
    lower=float(np.quantile(u[boot].mean(1),.05))
    checks=dict(actual_change=changed>=8,all_contexts_point_nonregression=all(c['nonregression'] for c in ctx),
                overall_utility_lower95_positive=lower>0)
    return dict(contexts=ctx,changed=changed,utility_mean=float(u.mean()),utility_lower95=lower,checks=checks,research_accept=all(checks.values()))
def main():
    p=argparse.ArgumentParser()
    for k in ('runtime','weights','previous','shot','out','state'):p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--workers',type=int,default=12);a=p.parse_args()
    need(1<=a.workers<=min(12,len(os.sched_getaffinity(0))),'worker limit')
    a.out.mkdir(parents=True,exist_ok=False)
    atomic(a.out/'code-ref.txt',subprocess.check_output(['git','-C',str(HERE),'rev-parse','HEAD']))
    c=database(a.state/'experience.sqlite3')
    g=c.execute('INSERT INTO generations(run,status) VALUES(?,?)',(str(a.out),'RUNNING')).lastrowid;c.commit()
    start=time.monotonic();report=dict(status='FAILED_OR_PARTIAL',generation=g,stage='preflight',promotion=False,
        research_accept=False,errors=[],regression=[],control=[],branch=[],repeat=[],evaluation=[])
    def checkpoint(stage):
        report.update(stage=stage,wall_seconds=time.monotonic()-start);save(a.out/'report.json',report)
        c.execute('UPDATE generations SET status=?,report=? WHERE id=?',(report['status'],str(a.out/'report.json'),g));c.commit()
    def phase(name,jobs):
        save(a.out/(name+'-plan.json'),jobs);checkpoint(name)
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
                    try:
                        z=fut.result();report[name].append(z)
                        c.execute('INSERT INTO battles VALUES(?,?,?,?)',(f"{g}:{z['id']}",g,name,encoded(z).decode()));c.commit()
                    except Exception as e:report['errors'].append(dict(job=j,error=repr(e)));stop=True
                try:N.resource(a)
                except Exception as e:report['stop_reason']=repr(e);stop=True
                checkpoint(name)
                print('EXPERIENCE001',g,name,len(report[name]),'/',len(jobs),'errors',len(report['errors']),flush=True)
                if not stop:
                    for _ in ready:submit()
        need(len(report[name])==len(jobs) and not report['errors'],'incomplete '+name)
    checkpoint('preflight')
    try:
        N.resource(a);W.inputs(a);W.adapted_cold()
        active=a.state/'incumbent.json'
        if not active.exists():save(active,empty())
        inc=a.out/'incumbent.json';save(inc,load(active));incsha=sha(inc)
        report['incumbent_sha256']=incsha
        templates,regs=prepare(a)
        anchor=a.out/'anchor.json';save(anchor,empty())
        reg=[dict(job=job(j,'regression',z['seed'],anchor),
                 expected={k:z[k] for k in (*N.SAME,'audit_sha256','metrics','reseed','roll')}) for j,z in regs]
        save(a.out/'source-plan.json',reg);phase('regression',[r['job'] for r in reg])
        expected={r['job']['id']:r['expected'] for r in reg}
        for z in report['regression']:
            need(all(z[k]==v for k,v in expected[z['id']].items()),'anchor regression')
        base=2000000+1000*g
        trainseeds=tuple(range(base+1,base+9));evalseeds=tuple(range(base+101,base+117))
        report.update(train_seeds=trainseeds,evaluation_seeds=evalseeds)
        phase('control',[job(j,'control',s,inc,collect=True) for j in templates for s in trainseeds])
        roots,jobs=branch_plan(report['control'],inc);save(a.out/'roots.json',roots);need(jobs,'no verified alternatives')
        phase('branch',jobs)
        reps=[]
        for att,dfn,s in CELLS:
            choices=[j for j in jobs if (j['attacker'],j['defender'])==(att,dfn)]
            if choices:
                x=min(choices,key=lambda j:j['id']);reps.append(dict(x,phase='repeat',id='repeat-'+x['id'],repeats=x['id']))
        phase('repeat',reps)
        idx={z['id']:z for z in report['branch']}
        for j,z in ((j,next(r for r in report['repeat'] if r['id']==j['id'])) for j in reps):
            b=idx[j['repeats']]
            need(all(z[k]==b[k] for k in (*N.SAME,'audit_sha256','menu_sha256','changes_sha256','metrics','reseed','roll')),'repeat parity')
        new=pairs(report['control'],roots,jobs,report['branch'],g,incsha)
        atomic(a.out/'experience-pairs.jsonl',b''.join(encoded(r)+b'\n' for r in new))
        with c:
            for r in new:append_pair(c,g,r)
        allrows=load_pairs(c);report.update(new_pairs=len(new),total_pairs=len(allrows),roots=len(roots))
        candidate,info=fit(allrows,g,incsha);save(a.out/'training.json',info);report['training']=info
        if candidate is None:
            report.update(status='GENERATION_NO_CANDIDATE');checkpoint('complete');return 0
        newpath=a.out/'candidate.json';save(newpath,candidate);newsha=sha(newpath)
        need(newsha!=incsha,'same model digest')
        report['candidate_sha256']=newsha
        phase('evaluation',[job(j,'evaluation',s,m,tag='-'+tag) for j in templates for s in evalseeds for m,tag in ((inc,'old'),(newpath,'new'))])
        ev=evaluate(report['evaluation'],evalseeds,incsha,newsha,g);save(a.out/'evaluation.json',ev)
        report['evaluation_summary']=ev
        if ev['research_accept']:
            # Internal research incumbent only, original H1 unchanged.
            save(active,candidate);report['research_accept']=True
        report.update(status='GENERATION_COMPLETE');checkpoint('complete');return 0
    except BaseException as e:
        report['error']=repr(e);checkpoint('partial');raise
    finally:c.close()
if __name__=='__main__':sys.exit(main())
