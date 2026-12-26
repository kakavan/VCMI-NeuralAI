#!/usr/bin/env python3
"""HUMAN002: exact replay then six portable human-action roots."""
import argparse,concurrent.futures as cf,os,subprocess,sys,time
from pathlib import Path
import snapshot001 as S
import snapshot001_worker as W
from human002_source import Source,ROOTS,SOURCE_SHA
from import_human041 import atomic,encoded,digest,need
from prepare_roots_r1b import load,sha
HERE=Path(__file__).resolve().parent
def save(p,z):atomic(p,encoded(z))
def launch(a,out,j):
    out.mkdir(parents=True,exist_ok=False);save(out/'job.json',j)
    cmd=['bwrap','--die-with-parent','--unshare-pid','--unshare-net','--ro-bind','/','/','--dev','/dev','--proc','/proc','--tmpfs','/tmp','--bind',str(out),str(out),'--',sys.executable,'-u',str(HERE/'human002_worker.py')]
    for k,v in (('runtime',a.runtime),('weights',a.weights),('out',out),('job',out/'job.json')):cmd+=['--'+k,str(v)]
    with (out/'worker.log').open('wb') as log:
        proc=subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,timeout=1400)
    need(proc.returncode==0,'HUMAN002 worker '+str(out))
    z=load(out/'result.json')
    need(z['status']=='PASS' and z['source_verified'] and z['source_sha256']==SOURCE_SHA and z['decisions']==92,'source replay gate')
    return z
def main():
    p=argparse.ArgumentParser()
    for k in ('runtime','weights','archive','out'):p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--workers',type=int,default=6);a=p.parse_args()
    need(1<=a.workers<=min(6,len(os.sched_getaffinity(0))),'worker limit')
    a.out.mkdir(parents=True,exist_ok=False)
    report=dict(status='FAILED_OR_PARTIAL',stage='preflight',source_sha256=SOURCE_SHA,training_labels=0,training=False,promotion=False,
        engine=W.ENGINE,model_sha256=W.B,workers=a.workers,roots=[],errors=[])
    start=time.monotonic()
    def checkpoint(stage):report['stage']=stage;save(a.out/'report.json',report)
    checkpoint('preflight')
    try:
        S.resources(a);W.inputs(a);src=Source(a.archive);save(a.out/'source-plan.json',src.plan())
        common=dict(archive=str(a.archive),first_wait=False)
        discovery=a.out/'discovery'
        checkpoint('exact-replay')
        report['discovery']=launch(a,discovery,dict(common,mode='discover',step=76))
        report['discovery_result_sha256']=sha(discovery/'result.json')
        ref=load(discovery/'decisions.json');need(len(ref)==92 and digest(encoded(ref))==report['discovery']['decision_sha256'],'discovery decisions')
        need(len(list((discovery/'captures').glob('step-*')))==92,'full legal menu capture')
        contracts=a.out/'contracts';contracts.mkdir()
        def root(task):
            step,label=task;folder=a.out/f'{step:03d}-{label}';folder.mkdir()
            base=folder/'base';graph=folder/'graph';pkg=folder/'package'
            b=launch(a,base,dict(common,mode='capture',step=step,reference=str(discovery)))
            need(b['decision_sha256']==report['discovery']['decision_sha256'] and b['native_sha256']==report['discovery']['native_sha256'],'full repeated source trajectory')
            m=S.package(base,pkg)
            need(m['root_side']==0 and m['step']==step and m['chosen']==ref[step-1]['chosen'],'human root identity')
            cap=discovery/'captures'/f'step-{step:03d}'
            need(sha(cap/'root-request.json')==m['root_request_sha256'],'capture raw request parity')
            g=launch(a,graph,dict(common,mode='graph',step=step,reference=str(base),package=str(pkg/'roots/root-0')))
            # W.warm graph mode compares its root request, prefix and suffix with
            # its reference directory, so reference must be the same step.
            proof=S.attach_histories(pkg,graph,m)
            native={}
            for line in (graph/'graph-proof/legal-actions.txt').read_text().splitlines():
                aid,cmd=line.split(' ',1);need(aid not in native,'duplicate native action');native[aid]=cmd
            need(set(native)==set(map(str,m['legal_ids'])),'full native legal map')
            inventory=digest(encoded(S.package_inventory(pkg)))
            contract=dict(id=f'H{step:03d}',package_sha256=inventory,root_request_sha256=m['root_request_sha256'],
                step=step,root_side=0,first=ref[0],native_actions=native)
            path=contracts/f'H{step:03d}.json';save(path,contract)
            return dict(id=contract['id'],step=step,label=label,actor=m['actor'],human_action=m['chosen'],
                legal_count=len(m['legal_ids']),package=str(pkg),package_sha256=inventory,contract=str(path),
                contract_sha256=sha(path),root_request_sha256=m['root_request_sha256'],graph_proof=proof,base=b,graph=g)
        # Each worker only reads its independent inputs and writes its lane.
        checkpoint('portable-roots');S.resources(a)
        with cf.ThreadPoolExecutor(max_workers=a.workers) as pool:
            futures={pool.submit(root,r):r for r in ROOTS}
            for f in cf.as_completed(futures):
                try:report['roots'].append(f.result())
                except Exception as e:report['errors'].append(dict(root=futures[f],error=repr(e)))
                checkpoint('portable-roots')
                print('HUMAN002_PROGRESS',len(report['roots']),'/',len(ROOTS),'errors',len(report['errors']),flush=True)
        need(len(report['roots'])==6 and not report['errors'],'portable root gate')
        report['roots'].sort(key=lambda x:x['step']);save(a.out/'roots.json',report['roots'])
        report.update(status='HUMAN002_PASS',full_replay_verified=True,human_legal_menus=48,defender_legal_menus=44,
            native_graph_roots=6,full_battles=13,decisions=13*92,cold_restore_verified=False)
        return 0
    except BaseException as e:report['error']=repr(e);raise
    finally:
        report['wall_seconds']=time.monotonic()-start;checkpoint('complete' if report['status']=='HUMAN002_PASS' else 'partial')
        print('HUMAN002_SUMMARY',report['status'],len(report['roots']),flush=True)
if __name__=='__main__':sys.exit(main())
