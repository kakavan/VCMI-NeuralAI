#!/usr/bin/env python3
"""RANGED002: tactical states from fresh deterministic source fights, paired interventions."""
import argparse,collections,concurrent.futures as cf,os,subprocess,sys,time
from pathlib import Path
import numpy as np
import snapshot001 as S
import snapshot001_worker as W
from import_human041 import atomic,encoded,digest,need
from prepare_roots_r1b import load,sha
HERE=Path(__file__).resolve().parent
PRIOR='58a4d5d8b2488194a4265c0e7563d3be5a5460f8569062c8ca8504e881d38c54'
SEEDS=tuple(range(991101,991105))
CONT=('strategy','frozen')
SOURCES=(('raid-defense','raid',1,('wait','raid','return')),
         ('team-defense','team',1,('secondary','raid','return','pursuit')),
         ('tempo-defense','tempo',1,('return','raid','pursuit')),
         ('team-attack','team',0,('cover','pursuit','return')))
def save(p,z):atomic(p,encoded(z))
def lines(p):
    import json
    return [json.loads(x) for x in p.read_text().splitlines()]
def launch(a,out,j):
    out.mkdir(parents=True,exist_ok=False);save(out/'job.json',j)
    cmd=['bwrap','--die-with-parent','--unshare-pid','--unshare-net','--ro-bind','/','/','--dev','/dev','--proc','/proc','--tmpfs','/tmp','--bind',str(out),str(out),'--',sys.executable,'-u',str(HERE/'ranged002_worker.py')]
    for k,v in (('runtime',a.runtime),('weights',a.weights),('out',out),('job',out/'job.json')):cmd+=['--'+k,str(v)]
    start=time.monotonic()
    with (out/'worker.log').open('wb') as log:
        proc=subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,timeout=1400)
    need(proc.returncode==0,'RANGED002 worker failed '+str(out))
    z=load(out/'result.json');need(z['status']=='PASS','worker result '+str(out))
    return dict(z,process_wall_seconds=time.monotonic()-start,result_sha256=sha(out/'result.json'))
def select(sources):
    """At most one early observed decision per requested category/source.
    Prefer partial returns for TEMPO, no terminal result used."""
    seen=set();roots=[];missing=[]
    for group,variant,s,quota,notes in sources:
        for cat in quota:
            pool=[n for n in notes[:-1] if n['step']>1 and n['side']==s and n['category']==cat and
                  n['canonical_sha256'] not in seen and len(n['menu'])>=2]
            if cat=='return' and variant=='tempo':
                pool.sort(key=lambda n:(not n['reason'].endswith('partial'),n['step']))
            if not pool:
                missing.append(dict(source=group,category=cat));continue
            n=pool[0];seen.add(n['canonical_sha256'])
            roots.append(dict(id=f'R{len(roots)+1:02d}',source=group,variant=variant,tactic_side=s,
                category=cat,step=n['step'],actor=n['actor'],round=n['round'],reason=n['reason'],
                baseline=n['chosen'],menu=n['menu'],request_sha256=n['request_sha256'],canonical_sha256=n['canonical_sha256']))
    return roots,missing
def make_job(r,action,seed,continuation,mode='branch'):
    return dict(mode=mode,root_id=r['id'],variant=r['variant'],tactic_side=r['tactic_side'],category=r['category'],
        action=action,seed=seed,policy='greedy005',continuation=continuation,step=r['step'],package=r['package'],
        reference=r['reference'],contract=r['contract'],contract_sha256=r['contract_sha256'],root_request_sha256=r['request_sha256'])
def generate(a,r):
    folder=a.out/'positions'/r['id'];folder.mkdir(parents=True)
    ref=a.out/'sources'/r['source'];base=folder/'base';graph=folder/'graph';pkg=folder/'package'
    j=dict(mode='capture',step=r['step'],variant=r['variant'],tactic_side=r['tactic_side'],first_wait=False,reference=str(ref))
    w=launch(a,base,j);m=S.package(base,pkg);src=pkg/'roots/root-0'
    for k in ('root-strategy.json','root-options.json'):
        (src/k).write_bytes((base/k).read_bytes());m['files'][k]=dict(sha256=sha(src/k),bytes=(src/k).stat().st_size)
    save(src/'manifest.json',m)
    g=launch(a,graph,dict(j,mode='graph',reference=str(base),package=str(src)))
    gp=S.attach_histories(pkg,graph,m)
    for k in ('root-strategy.json','root-options.json'):
        need((base/k).read_bytes()==(graph/k).read_bytes(),'memory graph parity')
    n=load(src/'root-options.json');need(n['menu']==r['menu'] and m['canonical_sha256']==r['canonical_sha256'] and
        m['root_request_sha256']==r['request_sha256'] and m['chosen']==r['baseline'],'selected root identity')
    native={}
    for line in (graph/'graph-proof/legal-actions.txt').read_text().splitlines():
        aid,cmd=line.split(' ',1);need(aid not in native,'duplicate native action');native[aid]=cmd
    need(set(native)==set(map(str,m['legal_ids'])),'legal mapping')
    rows=load(base/'decisions.json')
    need(digest(encoded(rows))==w['decision_sha256']==g['decision_sha256'],'source trace')
    inv=digest(encoded(S.package_inventory(pkg)))
    contract=dict(id=r['id'],package_sha256=inv,root_request_sha256=m['root_request_sha256'],
        step=m['step'],root_side=m['root_side'],first=rows[0],native_actions=native)
    cp=a.out/'contracts'/f"{r['id']}.json";save(cp,contract)
    r=dict(r,package=str(pkg),reference=str(base),contract=str(cp),contract_sha256=sha(cp),
        package_sha256=inv,capture=w,graph=g,graph_proof=gp,state_sha256=sha(src/'root-strategy.json'))
    parity=launch(a,folder/'parity',make_job(r,r['baseline'],0,'strategy','parity'))
    need(parity['bootstrap_actions']==0 and parity['prefix_omitted']==r['step']-1,'parity prefix')
    return dict(r,parity=parity)
def summarize(roots,rows):
    idx={(z['root_id'],z['action'],z['seed'],z['continuation']):z for z in rows}
    need(len(idx)==len(rows),'unique branch keys')
    result=[]
    for r in roots:
        for s in SEEDS:
            group=[idx[r['id'],v['action'],s,k] for v in r['menu'] for k in CONT]
            need(len({x['pre_action_rng'] for x in group})==1,'paired root RNG')
        for v in r['menu'][1:]:
            sets={}
            for k in CONT:
                pairs=[]
                for s in SEEDS:
                    x=idx[r['id'],v['action'],s,k];b=idx[r['id'],r['baseline'],s,k]
                    a=x['tactic_metrics'];c=b['tactic_metrics']
                    pairs.append(dict(seed=s,enemy_gain=100*(x['enemy_loss']-b['enemy_loss']),
                        own_change=100*(x['own_loss']-b['own_loss']),win_change=x['win']-b['win'],
                        shooter_remaining_gain=100*(a['own_shooter_remaining']-c['own_shooter_remaining']),
                        supremacy_change=int(a['supremacy'] is not None)-int(c['supremacy'] is not None),
                        actor_hp_next=x['local']['actor_hp_next_activation'],base_actor_hp_next=b['local']['actor_hp_next_activation']))
                sets[k]=dict(pairs=pairs,mean={m:float(np.mean([x[m] for x in pairs])) for m in
                    ('enemy_gain','own_change','win_change','shooter_remaining_gain','supremacy_change')})
            result.append(dict(root_id=r['id'],category=r['category'],variant=r['variant'],actor=r['actor'],
                baseline=r['baseline'],action=v['action'],role=v['role'],continuations=sets))
    return result
def main():
    p=argparse.ArgumentParser()
    for k in ('runtime','weights','approved','out'):p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--workers',type=int,default=12);a=p.parse_args()
    need(1<=a.workers<=min(12,len(os.sched_getaffinity(0))),'worker limit')
    a.out.mkdir(parents=True,exist_ok=False);(a.out/'contracts').mkdir();(a.out/'sources').mkdir();(a.out/'positions').mkdir()
    report=dict(status='FAILED_OR_PARTIAL',stage='preflight',training=False,promotion=False,
        scope='equal B13 armies; new deterministic unseeded tactical trajectories inspired by prior seeded results; source cases are development only',
        seeds=SEEDS,continuations=CONT,workers=a.workers,engine=W.ENGINE,model_sha256=W.B,
        sources=[],roots=[],branches=[],errors=[])
    start=time.monotonic()
    def checkpoint(stage):report['stage']=stage;save(a.out/'report.json',report)
    checkpoint('preflight')
    try:
        S.resources(a);W.inputs(a);W.adapted_cold()
        need(sha(a.approved/'report.json')==PRIOR,'RANGED001 report pin')
        prior=load(a.approved/'report.json');need(prior['status']=='RANGED001_PASS' and len(prior['battles'])==176,'prior coverage')
        def pool(items,n,fn,dest,label):
            S.resources(a);begin=time.monotonic();done=0
            with cf.ThreadPoolExecutor(max_workers=n) as ex:
                it=iter(items);pending={}
                def submit():
                    try:item=next(it)
                    except StopIteration:return
                    pending[ex.submit(fn,item)]=item
                for _ in range(n):submit()
                while pending:
                    ready,_=cf.wait(pending,return_when=cf.FIRST_COMPLETED)
                    for f in ready:
                        item=pending.pop(f)
                        try:dest.append(f.result());done+=1
                        except Exception as e:report['errors'].append(dict(stage=label,item=item,error=repr(e)))
                    checkpoint(label)
                    print('RANGED002_PROGRESS',label,done,'/',len(items),'errors',len(report['errors']),
                          'ETA_s',round((time.monotonic()-begin)/max(1,done)*(len(items)-done),1),flush=True)
                    if not report['errors']:
                        for _ in ready:submit()
            need(done==len(items) and not report['errors'],'phase failed '+label)
            report[label+'_seconds']=time.monotonic()-begin;checkpoint(label)
        def discover(spec):
            group,v,s,quota=spec
            z=launch(a,a.out/'sources'/group,dict(mode='discover',step=1,variant=v,tactic_side=s,first_wait=False))
            return dict(id=group,variant=v,side=s,result=z)
        pool(list(SOURCES),min(4,a.workers),discover,report['sources'],'discovery')
        source_notes=[(g,v,s,q,lines(a.out/'sources'/g/'tactic-audit.jsonl')) for g,v,s,q in SOURCES]
        chosen,missing=select(source_notes);report['missing_categories']=missing
        need(chosen,'no eligible tactical states');save(a.out/'source-plan.json',chosen)
        report['planned_roots']=len(chosen);checkpoint('selected')
        pool(chosen[:1],1,lambda r:generate(a,r),report['roots'],'capture_smoke')
        pool(chosen[1:],min(4,a.workers),lambda r:generate(a,r),report['roots'],'capture')
        roots=sorted(report['roots'],key=lambda x:x['id']);report['roots']=roots
        save(a.out/'roots.json',roots)
        jobs=[make_job(r,v['action'],s,k) for r in roots for s in SEEDS for k in CONT for v in r['menu']]
        report['planned_branches']=len(jobs);need(len(jobs)<=416,'branch budget')
        save(a.out/'plan.json',jobs)
        def trial(j):
            z=launch(a,a.out/'branches'/f"{j['root_id']}-a{j['action']}-s{j['seed']}-{j['continuation']}",j)
            need(z['root_id']==j['root_id'] and z['action']==j['action'] and z['seed']==j['seed'] and
                 z['continuation']==j['continuation'] and z['snapshot_sha256']==j['root_request_sha256'],'branch identity')
            need(z['bootstrap_actions']==0 and z['prefix_omitted']==j['step']-1,'branch restore proof')
            return z
        n=len(roots[0]['menu'])*len(CONT)
        pool(jobs[:n],min(n,a.workers),trial,report['branches'],'branch_smoke')
        pool(jobs[n:],a.workers,trial,report['branches'],'branches')
        save(a.out/'paired-summary.json',summarize(roots,report['branches']))
        for r in roots:need(digest(encoded(S.package_inventory(Path(r['package']))))==r['package_sha256'],'package mutated')
        report.update(status='RANGED002_PASS',executed=sum(z['executed'] for z in report['branches']),
                      prefix_omitted=sum(z['prefix_omitted'] for z in report['branches']))
        return 0
    except BaseException as e:report['error']=repr(e);raise
    finally:
        report['wall_seconds']=time.monotonic()-start;checkpoint('complete' if report['status']=='RANGED002_PASS' else 'partial')
        print('RANGED002_SUMMARY',report['status'],len(report['roots']),len(report['branches']),flush=True)
if __name__=='__main__':sys.exit(main())
