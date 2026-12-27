#!/usr/bin/env python3
"""LESSON062A: paired target alternatives from verified native snapshots."""
import argparse,concurrent.futures as cf,os,shutil,subprocess,sys,time,statistics
from pathlib import Path
import snapshot061 as T
import snapshot001 as S
import snapshot001_worker as W
import night056 as N
from snapshot061_state import pack_state,restore_state
from ranged002_worker import lines
from import_human041 import atomic,encoded,digest,need
from prepare_roots_r1b import load,sha
HERE=Path(__file__).resolve().parent
PRIOR='879204ba63274090eff56664d2034409545c40ecaccd4749bec04d71361263dc'
SEEDS=tuple(range(1000801,1000809))
EXTRA=(8,10)
def save(p,z):atomic(p,encoded(z))
def prepare(a):
    need(sha(a.previous/'report.json')==PRIOR,'SNAPSHOT061 report pin')
    r=load(a.previous/'report.json')
    need(r['status']=='SNAPSHOT061_PASS' and r['full_suffix_parity'] and len(r['roots'])==12,'source gate')
    dest=a.out/'roots';dest.mkdir()
    roots=[]
    for old in r['roots']:
        if old['category']!='early_shot':continue
        name=old['id'];src=a.previous/'roots'/name;folder=dest/name;folder.mkdir()
        pkg=folder/'package';shutil.copytree(src/'package',pkg)
        need(digest(encoded(S.package_inventory(pkg)))==old['package_sha256'],'old sealed package')
        need(load(src/'cold/result.json')==old['cold'],'old cold receipt')
        shutil.copy2(src/'graph/graph-proof/legal-actions.txt',folder/'legal-actions.txt')
        shutil.copy2(src/'cold/result.json',folder/'parity-result.json')
        roots.append(dict(id=name,source=old['source'],step=old['step'],package=str(pkg),
            package_sha256=old['package_sha256'],state_sha256=old['policy_state_sha256'],
            reference=str(src/'base')))
    need(len(roots)==4,'four existing shooter roots')
    # Two predeclared early shots for the weak defending SAFE policy.
    source=a.previous/'discovery/ranged-safe'
    old=next(x for x in r['discoveries'] if x['name']=='ranged-safe')
    need(sha(source/'result.json')==old['result_sha256'],'source trajectory result')
    notes=lines(source/'tactic-audit.jsonl')
    need(sha(source/'tactic-audit.jsonl')==old['result']['audit_sha256'],'source trajectory notes')
    for step in EXTRA:
        n=notes[step-1];need(n['side']==1 and n['round']==1 and n['action']['type']==4,'extra root identity')
        name='defense-shot-'+str(step);folder=dest/name;folder.mkdir();j=T.common('ranged','safe')
        base=folder/'base';b=T.launch(a,base,dict(j,mode='capture',step=step,reference=str(source)))
        need(all(b[k]==old['result'][k] for k in ('decision_sha256','native_sha256','terminal','audit_sha256')),'extra capture parity')
        pkg=folder/'package';m=S.package(base,pkg)
        v=pack_state(['ranged','safe'],[False,True],n);restore_state(v);save(pkg/'policy-state.json',v)
        graph=folder/'graph';T.launch(a,graph,dict(j,mode='graph',step=step,reference=str(base),package=str(pkg/'roots/root-0')))
        S.attach_histories(pkg,graph,m)
        pin=digest(encoded(S.package_inventory(pkg)));state_sha=sha(pkg/'policy-state.json')
        cold=T.launch(a,folder/'cold',dict(j,mode='cold',step=step,seed=0,variant='base',root_id=name,
            package=str(pkg),reference=str(base),package_sha256=pin,state_sha256=state_sha))
        need(cold['full_tactic_plan_parity'] and cold['bootstrap_actions']==0 and cold['prefix_omitted']==step-1,'extra cold parity')
        shutil.copy2(graph/'graph-proof/legal-actions.txt',folder/'legal-actions.txt')
        roots.append(dict(id=name,source='ranged-safe',step=step,package=str(pkg),package_sha256=pin,
            state_sha256=state_sha,reference=str(base)))
    need(len(roots)==6,'root count')
    jobs=[]
    for root in roots:
        pkg=Path(root['package']);folder=pkg.parent;src=pkg/'roots/root-0'
        v=load(pkg/'policy-state.json');m=load(src/'manifest.json');base=Path(root['reference'])
        need(digest(encoded(S.package_inventory(pkg)))==root['package_sha256'],'package pin')
        need(sha(pkg/'policy-state.json')==root['state_sha256'],'policy pin')
        first=load(base/'decisions.json')[0];natural=load(src/'root-decision.json')
        native={}
        for line in (folder/'legal-actions.txt').read_text().splitlines():
            aid,cmd=line.split(' ',1);need(aid not in native,'duplicate native action');native[aid]=cmd
        need(set(native)==set(map(str,m['legal_ids'])),'native map')
        # All available shots, no outcome-based selection or substitution.
        menu=sorted(i for i in m['legal_ids'] if m['action_types'][str(i)]==4)
        need(natural['chosen'] in menu and len(menu)>=2,'multiple legal shot targets')
        need(natural['action']['type']==4 and v['step']==root['step'],'shooter root')
        c=dict(id=root['id'],package_sha256=root['package_sha256'],root_request_sha256=m['root_request_sha256'],
            step=root['step'],root_side=m['root_side'],first=first,native_actions=native)
        path=folder/'contract.json';save(path,c)
        root.update(baseline=natural['chosen'],menu=menu,side=m['root_side'],actor=v['actor'],
            round=v['round'],attacker=v['names'][0],defender=v['names'][1],enabled=v['enabled'],
            root_request_sha256=m['root_request_sha256'],contract=str(path),contract_sha256=sha(path))
        common={k:root[k] for k in ('step','package','package_sha256','state_sha256','baseline','attacker','defender','enabled','root_request_sha256','contract','contract_sha256')}
        for seed in SEEDS:
            for aid in menu:jobs.append(dict(common,root_id=root['id'],seed=seed,action=aid,policy='greedy005',repeat=0))
        for aid in (natural['chosen'],next(x for x in menu if x!=natural['chosen'])):
            jobs.append(dict(common,root_id=root['id'],seed=SEEDS[0],action=aid,policy='greedy005',repeat=1))
    save(a.out/'roots.json',roots);save(a.out/'plan.json',jobs)
    return roots,jobs
def launch(a,j):
    N.resource(a)
    out=a.out/'branches'/f"{j['root_id']}-a{j['action']}-s{j['seed']}-r{j['repeat']}"
    out.mkdir(parents=True,exist_ok=False);save(out/'job.json',j)
    cmd=['bwrap','--die-with-parent','--unshare-pid','--unshare-net','--ro-bind','/','/','--dev','/dev','--proc','/proc','--tmpfs','/tmp','--bind',str(out),str(out),'--',sys.executable,'-u',str(HERE/'lesson062a_worker.py')]
    for k,v in (('runtime',a.runtime),('weights',a.weights),('out',out),('job',out/'job.json')):cmd+=['--'+k,str(v)]
    with (out/'worker.log').open('wb') as log:
        proc=subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,timeout=1400)
    need(proc.returncode==0,'branch failure '+str(out))
    z=load(out/'result.json');need(z['status']=='PASS' and all(z[k]==j[k] for k in ('root_id','action','seed','contract_sha256','package_sha256','state_sha256')),'branch identity')
    need(z['bootstrap_actions']==0 and z['prefix_omitted']==j['step']-1 and z['snapshot_sha256']==j['root_request_sha256'],'restore identity')
    return dict(z,repeat=j['repeat'],lane=str(out),result_sha256=sha(out/'result.json'))
def summarize(roots,rows):
    idx={(z['root_id'],z['action'],z['seed'],z['repeat']):z for z in rows};need(len(idx)==len(rows),'duplicate branch')
    comparisons=[]
    for r in roots:
        for seed in SEEDS:
            block=[idx[r['id'],aid,seed,0] for aid in r['menu']]
            need(len({z['pre_action_rng'] for z in block})==1,'paired root RNG')
        for aid in r['menu']:
            if aid==r['baseline']:continue
            pairs=[]
            for seed in SEEDS:
                b=idx[r['id'],r['baseline'],seed,0];v=idx[r['id'],aid,seed,0]
                pairs.append(dict(seed=seed,own_loss_delta_pp=100*(v['own_loss']-b['own_loss']),
                    enemy_loss_delta_pp=100*(v['enemy_loss']-b['enemy_loss']),win_delta=v['win']-b['win']))
            keys=('own_loss_delta_pp','enemy_loss_delta_pp','win_delta')
            comparisons.append(dict(root_id=r['id'],source=r['source'],action=aid,baseline=r['baseline'],
                pairs=pairs,mean={k:statistics.mean(x[k] for x in pairs) for k in keys},
                pareto_better=sum(x['own_loss_delta_pp']<=0 and x['enemy_loss_delta_pp']>=0 and x['win_delta']>=0 and any(x[k]!=0 for k in keys) for x in pairs),
                pareto_worse=sum(x['own_loss_delta_pp']>=0 and x['enemy_loss_delta_pp']<=0 and x['win_delta']<=0 and any(x[k]!=0 for k in keys) for x in pairs)))
    reps=[z for z in rows if z['repeat']==1];need(len(reps)==12,'repeat coverage')
    for z in reps:
        b=idx[z['root_id'],z['action'],z['seed'],0]
        need(all(z[k]==b[k] for k in (*N.SAME,'reseed','roll','audit_sha256','intervention_sha256')),'seeded repeat parity')
    return comparisons
def main():
    p=argparse.ArgumentParser()
    for k in ('runtime','weights','previous','out'):p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--workers',type=int,default=12);a=p.parse_args()
    need(1<=a.workers<=min(12,len(os.sched_getaffinity(0))),'worker limit')
    a.out.mkdir(parents=True,exist_ok=False);atomic(a.out/'code-ref.txt',subprocess.check_output(['git','-C',str(HERE),'rev-parse','HEAD']))
    start=time.monotonic();report=dict(status='FAILED_OR_PARTIAL',stage='preflight',training=False,promotion=False,training_labels=0,errors=[],branches=[])
    def checkpoint(stage):
        report.update(stage=stage,wall_seconds=time.monotonic()-start);save(a.out/'report.json',report)
    checkpoint('preflight')
    try:
        N.resource(a);W.inputs(a);W.adapted_cold()
        roots,jobs=prepare(a);report['planned']=len(jobs);checkpoint('branches')
        with cf.ThreadPoolExecutor(max_workers=a.workers) as pool:
            it=iter(jobs);pending={};stop=False
            def submit():
                try:j=next(it)
                except StopIteration:return
                pending[pool.submit(launch,a,j)]=j
            for _ in range(a.workers):submit()
            while pending:
                done,_=cf.wait(pending,return_when=cf.FIRST_COMPLETED)
                for f in done:
                    j=pending.pop(f)
                    try:report['branches'].append(f.result())
                    except Exception as e:report['errors'].append(dict(job=j,error=repr(e)));stop=True
                try:N.resource(a)
                except Exception as e:report['stop_reason']=repr(e);stop=True
                checkpoint('branches')
                print('LESSON062A_PROGRESS',len(report['branches']),'/',len(jobs),'errors',len(report['errors']),flush=True)
                if not stop:
                    for _ in done:submit()
        need(len(report['branches'])==len(jobs) and not report['errors'],'incomplete branches')
        rows=report['branches'];pairs=summarize(roots,rows);save(a.out/'paired-summary.json',pairs)
        for r in roots:need(digest(encoded(S.package_inventory(Path(r['package']))))==r['package_sha256'],'input package changed')
        report.update(status='LESSON062A_COMPLETE',roots=len(roots),unique_branches=len(rows)-12,repeats=12,
            comparisons=len(pairs),executed=sum(z['executed'] for z in rows),scope='pilot only; fixed continuation; no certified optimal actions or training labels')
        checkpoint('complete');return 0
    except BaseException as e:report['error']=repr(e);checkpoint('partial');raise
if __name__=='__main__':sys.exit(main())
