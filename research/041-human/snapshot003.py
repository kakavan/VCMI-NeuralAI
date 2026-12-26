#!/usr/bin/env python3
"""SNAPSHOT003: first actual native counterfactual campaign using reusable package API."""
import argparse,collections,concurrent.futures as cf,os,subprocess,sys,time
from pathlib import Path
import snapshot001 as S
import snapshot001_worker as W
import snapshot002 as B
import native_branch003 as N
from import_human041 import atomic,encoded,digest,need
from prepare_roots_r1b import load,sha
HERE=Path(__file__).resolve().parent
BENCH='7a23853dec3ed242f86aa0f4fd5813fc0224149d7902a8709fc212db9ca08279'
SEEDS=tuple(range(970101,970105))
POLICIES=N.POLICIES
def save(p,z):atomic(p,encoded(z))
def pick_menu(m,known):
    # Predeclared outcome-independent menu; never require a warm run for new choices.
    ids=m['legal_ids'];types=m['action_types'];selected=list(known)
    need(len(selected)==2 and len(set(selected))==2 and set(selected)<=set(ids),'known actions')
    for kind in (0,2,3,4,1):
        pool=[i for i in ids if i not in selected and types[str(i)]==kind]
        if pool:selected.append(min(pool))
        if len(selected)==4:break
    need(len(selected)==4,'four legal actions required')
    return selected
def seal(a):
    # Verify the original snapshot001 packages and reference controls. Only use prior results as regression controls.
    cases,packages=B.prepare(a.source);report=load(a.source/'report.json')
    dest=a.out/'contracts';dest.mkdir()
    roots=[]
    for r in report['roots']:
        folder=a.source/r['id'];pkg=folder/'package';m=r['manifest'];src=pkg/'roots/root-0'
        native={}
        for line in (folder/'graph/graph-proof/legal-actions.txt').read_text().splitlines():
            aid,cmd=line.split(' ',1);need(aid not in native,'duplicate native action');native[aid]=cmd
        need(set(native)==set(map(str,m['legal_ids'])),'legal map coverage')
        proof=W.proof_graph(src,folder/'graph/graph-proof',load(src/'root-decision.json'),m['prefix_side_actions'])
        need(proof==r['graph_proof'],'approved graph proof')
        rows=load(folder/'base/decisions.json')
        need(digest(encoded(rows))==r['base']['decision_sha256'],'first bootstrap record')
        need(rows[m['step']-1]==load(src/'root-decision.json'),'root record')
        known=[r['actions']['base'],r['actions']['alternative']];menu=pick_menu(m,known)
        contract=dict(id=r['id'],package_sha256=r['package_sha256'],root_request_sha256=m['root_request_sha256'],
            step=m['step'],root_side=m['root_side'],first=rows[0],native_actions=native)
        p=dest/f"{r['id']}.json";save(p,contract)
        roots.append(dict(id=r['id'],package=str(pkg),contract=str(p),contract_sha256=sha(p),step=m['step'],
            side=m['root_side'],actor=m['actor'],baseline=known[0],known=known,menu=menu,
            types={str(i):m['action_types'][str(i)] for i in menu},native_actions={str(i):native[str(i)] for i in menu},
            root_request_sha256=m['root_request_sha256'],package_sha256=r['package_sha256']))
    return roots,cases,packages
def launch(a,out,j):
    out.mkdir(parents=True,exist_ok=False);save(out/'job.json',j)
    cmd=['bwrap','--die-with-parent','--unshare-pid','--unshare-net','--ro-bind','/','/','--dev','/dev','--proc','/proc','--tmpfs','/tmp','--bind',str(out),str(out),'--',sys.executable,'-u',str(HERE/'native_branch003.py')]
    for k,v in (('runtime',a.runtime),('weights',a.weights),('out',out),('job',out/'job.json')):cmd+=['--'+k,str(v)]
    start=time.monotonic()
    with (out/'worker.log').open('wb') as log:
        proc=subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,timeout=1400)
    need(proc.returncode==0,'native branch failed '+str(out))
    z=load(out/'result.json')
    need(z['status']=='PASS' and all(z[k]==j[k] for k in ('root_id','action','seed','policy','contract_sha256')),'branch identity')
    need(z['bootstrap_actions']==0 and z['prefix_omitted']==j['step']-1,'zero replay')
    need(z['snapshot_sha256']==j['root_request_sha256'],'observation identity')
    return dict(z,process_wall_seconds=time.monotonic()-start,result_sha256=sha(out/'result.json'))
def summarize(roots,table):
    idx={(z['root_id'],z['action'],z['seed'],z['policy']):z for z in table}
    need(len(idx)==len(table),'duplicate branch identity')
    result=[]
    for p in roots:
        for s in SEEDS:
            for k in POLICIES:
                block=[idx[p['id'],aid,s,k] for aid in p['menu']]
                need(len({z['pre_action_rng'] for z in block})==1,'paired root RNG mismatch')
        for action in p['menu'][1:]:
            pairs=[]
            for s in SEEDS:
                for k in POLICIES:
                    x,b=idx[p['id'],action,s,k],idx[p['id'],p['baseline'],s,k]
                    pairs.append(dict(seed=s,policy=k,enemy_gain=100*(x['enemy_loss']-b['enemy_loss']),
                        own_change=100*(x['own_loss']-b['own_loss']),win_change=x['win']-b['win']))
            result.append(dict(root_id=p['id'],action=action,baseline=p['baseline'],pairs=pairs,
                mean={k:sum(z[k] for z in pairs)/len(pairs) for k in ('enemy_gain','own_change','win_change')}))
    return result
def main():
    p=argparse.ArgumentParser()
    for k in ('runtime','weights','source','bench','out'):p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--workers',type=int,default=12);a=p.parse_args()
    need(1<=a.workers<=min(12,len(os.sched_getaffinity(0))),'worker limit')
    a.out.mkdir(parents=True,exist_ok=False)
    report=dict(status='FAILED_OR_PARTIAL',stage='preflight',training=False,promotion=False,
        scope='native B13 Castle mirror; five approved packages, cold-only new action branches',
        seeds=SEEDS,policies=POLICIES,workers=a.workers,regression=[],branches=[])
    start=time.monotonic()
    def checkpoint(stage):report['stage']=stage;save(a.out/'report.json',report)
    checkpoint('preflight')
    try:
        S.resources(a);W.inputs(a);W.adapted_cold()
        need(sha(a.bench/'report.json')==BENCH,'approved benchmark digest')
        approved=load(a.bench/'report.json')
        need(approved['status']=='SNAPSHOT002_PASS' and approved['completed']==210,'benchmark gate')
        roots,cases,packages=seal(a);save(a.out/'roots.json',roots)
        def job(r,aid,s,k):
            return dict(root_id=r['id'],action=aid,seed=s,policy=k,step=r['step'],package=r['package'],
                contract=r['contract'],contract_sha256=r['contract_sha256'],root_request_sha256=r['root_request_sha256'])
        regression=[job(r,aid,W.SEEDS[0],'greedy005') for r in roots for aid in r['known']]
        branches=[job(r,aid,s,k) for r in roots for s in SEEDS for k in POLICIES for aid in r['menu']]
        need(len(regression)==10 and len(branches)==160,'planned coverage')
        save(a.out/'plan.json',dict(regression=regression,branches=branches))
        report['planned']=dict(regression=len(regression),branches=len(branches))
        def phase(name,jobs,workers):
            checkpoint(name);beg=time.monotonic();done=0
            for off in range(0,len(jobs),workers):
                S.resources(a)
                block=jobs[off:off+workers]
                with cf.ThreadPoolExecutor(max_workers=workers) as pool:
                    futures={}
                    for j in block:
                        lane=a.out/name/f"{j['root_id']}-a{j['action']}-s{j['seed']}-{j['policy']}"
                        futures[pool.submit(launch,a,lane,j)]=j
                    errors=[]
                    for f in cf.as_completed(futures):
                        j=futures[f]
                        try:
                            z=f.result()
                            if name=='regression':
                                c=next(x for x in cases if x['root_id']==z['root_id'] and x['action']==z['action'])
                                B.compare(c,'cold',z,z['seed'])
                            report[name].append(z);done+=1
                        except Exception as e:errors.append(dict(job=j,error=repr(e)))
                        checkpoint(name)
                        print('SNAPSHOT003_PROGRESS',name,done,'/',len(jobs),'ETA_s',round((time.monotonic()-beg)/max(done,1)*(len(jobs)-done),1),flush=True)
                    if errors:report['errors']=errors;raise ValueError('branch batch failed')
            need(done==len(jobs),'phase incomplete')
            report[name+'_wall_seconds']=time.monotonic()-beg;checkpoint(name)
        phase('regression',regression,min(a.workers,4))
        print('NATIVE_BRANCH_REGRESSION_PASS',flush=True)
        phase('branches',branches,a.workers)
        for path,h in packages.items():need(digest(encoded(S.package_inventory(Path(path))))==h,'source package changed')
        save(a.out/'paired-summary.json',summarize(roots,report['branches']))
        report.update(status='SNAPSHOT003_PASS',executed=sum(z['executed'] for z in report['branches']),
            prefix_omitted=sum(z['prefix_omitted'] for z in report['branches']),new_actions=sum(len(r['menu'])-len(r['known']) for r in roots))
        return 0
    except BaseException as e:report['error']=repr(e);raise
    finally:
        report['wall_seconds']=time.monotonic()-start;checkpoint('complete' if report['status']=='SNAPSHOT003_PASS' else 'partial')
        print('SNAPSHOT003_SUMMARY',report['status'],len(report['branches']),'/160',flush=True)
if __name__=='__main__':sys.exit(main())
