#!/usr/bin/env python3
"""SNAPSHOT001 — automatic capture, new portable package and terminal restore tests."""
import argparse,collections,concurrent.futures as cf,hashlib,json,os,shutil,subprocess,sys,time
from pathlib import Path
from import_human041 import atomic,encoded,need,digest
from prepare_roots_r1b import sha,load,KEYS
import snapshot001_worker as W
HERE=Path(__file__).resolve().parent
GIB=1024**3
SEEDS=W.SEEDS
ROOTS=(('early-1',1,False),('early-2',2,False),('middle',12,False),('late',None,False),('wait-path',12,True))
def save(p,z):atomic(p,encoded(z))
def resources(a):
    need(shutil.disk_usage(a.out).free>=100*GIB,'disk reserve 100 GiB')
    avail=int(next(x.split()[1] for x in Path('/proc/meminfo').read_text().splitlines() if x.startswith('MemAvailable:')))
    need(avail>=max(16,3*a.workers)*1024**2,'RAM reserve')
    need(not (a.out.parent/'STOP').exists(),'STOP requested')

def launch(a,out,job):
    out.mkdir(parents=True,exist_ok=False);save(out/'job.json',job)
    cmd=['bwrap','--die-with-parent','--unshare-pid','--unshare-net','--ro-bind','/','/','--dev','/dev','--proc','/proc','--tmpfs','/tmp','--bind',str(out),str(out),'--',sys.executable,'-u',str(HERE/'snapshot001_worker.py')]
    for k,v in (('runtime',a.runtime),('weights',a.weights),('out',out),('job',out/'job.json')):cmd+=['--'+k,str(v)]
    started=time.monotonic()
    with (out/'worker.log').open('wb') as log:
        proc=subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,timeout=1400)
    need(proc.returncode==0,'worker failed '+str(out))
    z=load(out/'result.json');need(z['status']=='PASS','worker status '+str(out))
    return dict(z,process_wall_seconds=time.monotonic()-started)

def package(base,folder):
    src=folder/'roots/root-0';src.mkdir(parents=True)
    meta=load(base/'root-meta.json');res=load(base/'result.json');step=meta['step']
    for k in KEYS:
        p=base/'snapshots'/str(step)/k
        need(sha(p)==res['snapshot']['root'][k],'captured snapshot pin '+k)
        shutil.copy2(p,src/k)
    for k in ('root-request.json','root-render.txt','prefix-actions.txt','root-decision.json'):
        shutil.copy2(base/k,src/k)
    shutil.copy2(base/'initial.txt',folder/'initial.txt')
    m=dict(root=0,**meta,root_request_sha256=sha(src/'root-request.json'),
           files={p.name:{'sha256':sha(p),'bytes':p.stat().st_size} for p in sorted(src.iterdir())})
    save(src/'manifest.json',m)
    return m

def attach_histories(folder,graph,m):
    src=folder/'roots/root-0';proof=graph/'graph-proof'
    z=W.proof_graph(src,proof,load(src/'root-decision.json'),m['prefix_side_actions'])
    need(z==load(graph/'result.json')['graph'],'graph receipt')
    hist=folder/'histories';hist.mkdir()
    for side in (0,1):
        k=f'state-{side}.txt';shutil.copy2(proof/k,hist/k)
    save(folder/'histories.json',{p.name:sha(p) for p in sorted(hist.iterdir())})
    return z

def check_alternate(base,alt,m):
    u=load(base/'result.json');v=load(alt/'result.json')
    need(all(u['snapshot']['root'][k]==v['snapshot']['root'][k] for k in W.SNAP_KEYS),'alternate pre-action snapshot differs')
    for name in ('root-request.json','root-render.txt','prefix-actions.txt','initial.txt'):
        need(sha(base/name)==sha(alt/name),'alternate root/prefix '+name)
    need(load(alt/'root-meta.json')['canonical_sha256']==m['canonical_sha256'],'alternate canonical root')
    need(load(alt/'root-decision.json')['chosen']!=m['chosen'],'alternate not different')

def package_inventory(p):
    return {str(f.relative_to(p)):sha(f) for f in sorted(p.rglob('*')) if f.is_file()}

def compare_cold(rows,root):
    for variant in ('base','alternative'):
        v=[r for r in rows if r['variant']==variant]
        need(len(v)==4 and collections.Counter(r['seed'] for r in v)=={0:1,SEEDS[0]:2,SEEDS[1]:1},'cold schedule coverage')
        same=[r for r in v if r['seed']==SEEDS[0]]
        keys=('executed','decision_sha256','native_sha256','terminal','root_post','pre_action_rng','reseed','roll')
        need(all(same[0][k]==same[1][k] for k in keys),'seeded duplicate diverges')
        seeded=[next(r for r in v if r['seed']==s) for s in SEEDS]
        need(seeded[0]['pre_action_rng']!=seeded[1]['pre_action_rng'],'different seed RNG collision')
        need(all(r['snapshot_sha256']==root['root_request_sha256'] and r['bootstrap_actions']==0 and r['prefix_omitted']==root['step']-1 for r in v),'root identity or prefix execution')
    for seed in SEEDS:
        pair=[next(r for r in rows if r['variant']==v and r['seed']==seed) for v in ('base','alternative')]
        need(pair[0]['pre_action_rng']==pair[1]['pre_action_rng'],'paired choices differ before action')

def main():
    p=argparse.ArgumentParser()
    for k in ('runtime','weights','out'):p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--workers',type=int,default=4);a=p.parse_args()
    need(1<=a.workers<=min(4,len(os.sched_getaffinity(0))),'worker limit')
    a.out.mkdir(parents=True,exist_ok=False)
    report=dict(status='FAILED_OR_PARTIAL',stage='preflight',engine=W.ENGINE,model_sha256=W.B,training=False,promotion=False,
        scope='native B13 Castle mirror, fresh roots, two distinct opening trajectories; no Gym or GUI snapshot compatibility claim',
        transport='separate root-0 slot per package, exact request and file manifest; no changes to native runtime',
        seeds=SEEDS,roots=[])
    start=time.monotonic()
    def checkpoint(stage):report['stage']=stage;save(a.out/'report.json',report)
    checkpoint('preflight')
    first=None;seen=set()
    try:
        resources(a);W.inputs(a);W.adapted_cold();need(shutil.which('bwrap'),'bubblewrap')
        for label,step,first_wait in ROOTS:
            if step is None:
                if first is None:
                    report['roots'].append(dict(id=label,status='BLOCKED',error='opening reference absent'));continue
                step=max(13,2*first//3)
            resources(a)
            folder=a.out/label;folder.mkdir()
            r=dict(id=label,step=step,first_wait=first_wait,status='FAILED_OR_PARTIAL',cold=[])
            report['roots'].append(r);checkpoint('capture-'+label)
            try:
                base=folder/'base';graph=folder/'graph';alt=folder/'alternative';pkg=folder/'package'
                r['base']=launch(a,base,dict(mode='capture',step=step,first_wait=first_wait))
                if label=='early-1':first=r['base']['decisions']
                m=package(base,pkg);r['manifest']=m
                need(m['canonical_sha256'] not in seen,'duplicate canonical root')
                seen.add(m['canonical_sha256'])
                r['graph']=launch(a,graph,dict(mode='graph',step=step,first_wait=first_wait,reference=str(base),package=str(pkg/'roots/root-0')))
                r['graph_proof']=attach_histories(pkg,graph,m)
                aid=W.alternate(m['legal_ids'],m['action_types'],m['chosen'])
                r['alternative']=launch(a,alt,dict(mode='alternate',step=step,first_wait=first_wait,reference=str(base),action=aid))
                check_alternate(base,alt,m)
                r['actions']={'base':m['chosen'],'alternative':aid}
                before=package_inventory(pkg);r['package_sha256']=digest(encoded(before))
                checkpoint('cold-'+label)
                def trial(t):
                    variant,seed,rep=t;refdir=base if variant=='base' else alt
                    return launch(a,folder/f'cold-{variant}-s{seed}-r{rep}',dict(mode='cold',root_id=label,
                        variant=variant,seed=seed,repeat=rep,package=str(pkg),reference=str(refdir)))
                # First verify both unseeded full trajectories, then seeded repeatability.
                for jobs in ([('base',0,1),('alternative',0,1)],
                    [(v,s,n) for v in ('base','alternative') for s,n in ((SEEDS[0],1),(SEEDS[0],2),(SEEDS[1],1))]):
                    resources(a)
                    with cf.ThreadPoolExecutor(max_workers=a.workers) as pool:
                        futures={pool.submit(trial,t):t for t in jobs};errors=[]
                        for f in cf.as_completed(futures):
                            try:r['cold'].append(f.result())
                            except Exception as e:errors.append(dict(job=futures[f],error=repr(e)))
                            checkpoint('cold-'+label)
                            print('SNAPSHOT001_PROGRESS',label,len(r['cold']),'/8',flush=True)
                    if errors:r['errors']=errors;raise ValueError('cold phase failed; later phase skipped')
                compare_cold(r['cold'],m)
                need(package_inventory(pkg)==before,'input package changed')
                r['status']='PASS'
                print('SNAPSHOT001_ROOT_PASS',label,'step',step,'8/8',flush=True)
            except Exception as e:
                r['error']=repr(e)
                print('SNAPSHOT001_ROOT_FAILED',label,repr(e),flush=True)
            finally:checkpoint('root-'+label)
        report['passed_roots']=sum(r['status']=='PASS' for r in report['roots'])
        report['completed_cold']=sum(len(r.get('cold',[])) for r in report['roots'])
        report['planned_cold']=len(ROOTS)*8
        report['prefix_actions_omitted']=sum(z['prefix_omitted'] for r in report['roots'] for z in r.get('cold',[]))
        report['status']='SNAPSHOT001_PASS' if report['passed_roots']==len(ROOTS) and report['completed_cold']==report['planned_cold'] else 'SNAPSHOT001_PARTIAL'
        return int(report['status']!='SNAPSHOT001_PASS')
    except BaseException as e:report['error']=repr(e);raise
    finally:
        report['wall_seconds']=time.monotonic()-start
        checkpoint('complete' if report['status']=='SNAPSHOT001_PASS' else 'partial')
        print('SNAPSHOT001_SUMMARY',report['status'],report.get('passed_roots',0),'/',len(ROOTS),flush=True)
if __name__=='__main__':sys.exit(main())
