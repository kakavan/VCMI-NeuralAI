#!/usr/bin/env python3
"""Native snapshot research R1: generate new packages, then use cold-only branch evaluator."""
import argparse,collections,concurrent.futures as cf,os,sys,time
from pathlib import Path
import snapshot001 as S
import snapshot001_worker as W
import snapshot002 as B
import snapshot003 as N
from import_human041 import atomic,encoded,digest,need
from prepare_roots_r1b import load,sha
PASS003='f028751d8abbca81003d779981a4b3cff960931216612fcd1ab67b15abf4eefc'
SEEDS=tuple(range(980101,980105))
STEPS=(5,18)
POLICIES=N.POLICIES
def save(p,z):atomic(p,encoded(z))
def initial_paths(ids,types,baseline):
    selected=[baseline]
    for kind in (0,1,2,3):
        pool=sorted(i for i in ids if i not in selected and types[str(i)]==kind)
        need(pool,'missing initial action class '+str(kind))
        selected.append(pool[0])
        if kind==2:
            need(len(pool)>1,'second initial move unavailable');selected.append(pool[len(pool)//2])
    need(len(selected)==len(set(selected))==6,'six initial paths')
    return selected
def menu(m):
    ids=m['legal_ids'];types=m['action_types'];selected=[m['chosen']]
    # Fixed type coverage, not selected by measured outcomes.
    for kind in (0,2,3,4,1):
        pool=sorted(i for i in ids if i not in selected and types[str(i)]==kind)
        if pool:selected.append(pool[0])
        if len(selected)==4:break
    for i in sorted(ids):
        if len(selected)==4:break
        if i not in selected:selected.append(i)
    need(len(selected)==4 and len(set(selected))==4,'four legal root actions')
    return selected
def make_job(r,action,seed,policy):
    return dict(root_id=r['id'],action=action,seed=seed,policy=policy,step=r['step'],package=r['package'],
        contract=r['contract'],contract_sha256=r['contract_sha256'],root_request_sha256=r['root_request_sha256'])
def generate(a,spec):
    ident=spec['id'];folder=a.out/'sources'/ident;folder.mkdir(parents=True)
    base=folder/'base';graph=folder/'graph';pkg=folder/'package'
    j=dict(mode='capture',step=spec['step'],first_wait=False,first_action=spec['first_action'],first_request_sha256=spec['first_request_sha256'])
    w=S.launch(a,base,j)
    m=S.package(base,pkg)
    g=S.launch(a,graph,dict(j,mode='graph',reference=str(base),package=str(pkg/'roots/root-0')))
    gp=S.attach_histories(pkg,graph,m)
    native={}
    for line in (graph/'graph-proof/legal-actions.txt').read_text().splitlines():
        aid,cmd=line.split(' ',1);need(aid not in native,'duplicate native action');native[aid]=cmd
    need(set(native)==set(map(str,m['legal_ids'])),'legal map coverage')
    rows=load(base/'decisions.json')
    need(digest(encoded(rows))==w['decision_sha256']==g['decision_sha256'],'source trajectory')
    need(rows[0]['chosen']==spec['first_action'] and rows[0]['request_sha256']==spec['first_request_sha256'],'first action identity')
    need(rows[m['step']-1]==load(pkg/'roots/root-0/root-decision.json'),'root record')
    inventory=digest(encoded(S.package_inventory(pkg)))
    contract=dict(id=ident,package_sha256=inventory,root_request_sha256=m['root_request_sha256'],
        step=m['step'],root_side=m['root_side'],first=rows[0],native_actions=native)
    cp=a.out/'contracts'/f'{ident}.json';save(cp,contract)
    choices=menu(m)
    return dict(id=ident,source_group=spec['source_group'],first_action=spec['first_action'],package=str(pkg),
        contract=str(cp),contract_sha256=sha(cp),step=m['step'],side=m['root_side'],actor=m['actor'],
        baseline=m['chosen'],menu=choices,types={str(i):m['action_types'][str(i)] for i in choices},
        native_actions={str(i):native[str(i)] for i in choices},root_request_sha256=m['root_request_sha256'],
        canonical_sha256=m['canonical_sha256'],package_sha256=inventory,source_decision_sha256=w['decision_sha256'],
        capture=w,graph=g,graph_proof=gp)
def main():
    p=argparse.ArgumentParser()
    for k in ('runtime','weights','source','approved','out'):p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--workers',type=int,default=12);a=p.parse_args()
    need(1<=a.workers<=min(12,len(os.sched_getaffinity(0))),'worker limit')
    a.out.mkdir(parents=True,exist_ok=False);(a.out/'contracts').mkdir();(a.out/'sources').mkdir()
    report=dict(status='FAILED_OR_PARTIAL',stage='preflight',training=False,promotion=False,
        scope='native B13 Castle mirror; six initial-action trajectories, two new states per trajectory; no independent formation holdout',
        engine=W.ENGINE,model_sha256=W.B,workers=a.workers,seeds=SEEDS,policies=POLICIES,roots=[],branches=[],errors=[])
    start=time.monotonic()
    def checkpoint(stage):report['stage']=stage;save(a.out/'report.json',report)
    checkpoint('preflight')
    try:
        S.resources(a);W.inputs(a);W.adapted_cold()
        need(sha(a.approved/'report.json')==PASS003,'approved SNAPSHOT003 report')
        approved=load(a.approved/'report.json')
        need(approved['status']=='SNAPSHOT003_PASS' and len(approved['branches'])==160,'approved branch gate')
        _,_=B.prepare(a.source)
        prev=load(a.source/'report.json')
        m=next(r['manifest'] for r in prev['roots'] if r['id']=='early-1')
        need(m['step']==1,'first root')
        actions=initial_paths(m['legal_ids'],m['action_types'],m['chosen'])
        specs=[dict(id=f'P{i:02d}-t{step}',source_group=f'P{i:02d}',step=step,first_action=aid,
                    first_request_sha256=m['root_request_sha256']) for i,aid in enumerate(actions,1) for step in STEPS]
        save(a.out/'source-plan.json',specs)
        report['planned']=dict(roots=len(specs),warm_controls=2*len(specs),branches=32*len(specs))
        def run_pool(items,workers,fn,on_result,label):
            S.resources(a)
            begin=time.monotonic();done=0
            with cf.ThreadPoolExecutor(max_workers=workers) as pool:
                it=iter(items);pending={}
                def submit():
                    try:item=next(it)
                    except StopIteration:return
                    pending[pool.submit(fn,item)]=item
                for _ in range(workers):submit()
                while pending:
                    ready,_=cf.wait(pending,return_when=cf.FIRST_COMPLETED)
                    for f in ready:
                        item=pending.pop(f)
                        try:on_result(f.result());done+=1
                        except Exception as e:report['errors'].append(dict(stage=label,item=item,error=repr(e)))
                    checkpoint(label)
                    print('NATIVE_RESEARCH_R1_PROGRESS',label,done,'/',len(items),'errors',len(report['errors']),
                          'ETA_s',round((time.monotonic()-begin)/max(1,done)*(len(items)-done),1),flush=True)
                    if not report['errors']:
                        for _ in ready:submit()
            need(done==len(items) and not report['errors'],'phase failed '+label)
            report[label+'_wall_seconds']=time.monotonic()-begin;checkpoint(label)
        # One small source block first; retain its results rather than rerunning it.
        checkpoint('sources_smoke')
        run_pool(specs[:2],min(2,a.workers),lambda spec:generate(a,spec),report['roots'].append,'sources_smoke')
        run_pool(specs[2:],min(4,a.workers),lambda spec:generate(a,spec),report['roots'].append,'sources')
        roots=sorted(report['roots'],key=lambda x:x['id']);report['roots']=roots
        need(len(roots)==12 and len({r['canonical_sha256'] for r in roots})==12,'unique new states')
        need(not ({r['canonical_sha256'] for r in roots}&{r['manifest']['canonical_sha256'] for r in prev['roots']}),'overlap prior roots')
        for g in {r['source_group'] for r in roots}:
            rows=[r for r in roots if r['source_group']==g]
            need(len(rows)==2 and len({r['source_decision_sha256'] for r in rows})==1,'same source trajectory replay mismatch')
        need(len({r['source_decision_sha256'] for r in roots})==6,'distinct initial trajectories')
        save(a.out/'roots.json',roots)
        jobs=[make_job(r,aid,s,k) for r in roots for s in SEEDS for k in POLICIES for aid in r['menu']]
        need(len(jobs)==384,'branch schedule')
        save(a.out/'plan.json',jobs)
        def trial(j):
            lane=a.out/'branches'/f"{j['root_id']}-a{j['action']}-s{j['seed']}-{j['policy']}"
            return N.launch(a,lane,j)
        # First four actions from one newly captured root, then fill workers.
        run_pool(jobs[:4],min(4,a.workers),trial,report['branches'].append,'branches_smoke')
        need(len({r['pre_action_rng'] for r in report['branches']})==1,'smoke paired RNG mismatch')
        run_pool(jobs[4:],a.workers,trial,report['branches'].append,'branches')
        N.SEEDS=SEEDS
        save(a.out/'paired-summary.json',N.summarize(roots,report['branches']))
        for r in roots:need(digest(encoded(S.package_inventory(Path(r['package']))))==r['package_sha256'],'package changed')
        report.update(status='NATIVE_RESEARCH_R1_PASS',executed=sum(z['executed'] for z in report['branches']),
            prefix_omitted=sum(z['prefix_omitted'] for z in report['branches']))
        return 0
    except BaseException as e:report['error']=repr(e);raise
    finally:
        report['wall_seconds']=time.monotonic()-start;checkpoint('complete' if report['status']=='NATIVE_RESEARCH_R1_PASS' else 'partial')
        print('NATIVE_RESEARCH_R1_SUMMARY',report['status'],len(report['roots']),'/12',len(report['branches']),'/384',flush=True)
if __name__=='__main__':sys.exit(main())
