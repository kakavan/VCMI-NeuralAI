#!/usr/bin/env python3
"""SNAPSHOT061: six discovery trajectories, 12 independently cold-restored roots."""
import argparse,concurrent.futures as cf,os,subprocess,sys,time
from pathlib import Path
import night056 as N
import snapshot001 as S
import snapshot001_worker as W
from snapshot061_state import select_roots,pack_state,restore_state
from ranged002_worker import lines
from import_human041 import atomic,encoded,digest,need
from prepare_roots_r1b import load,sha
HERE=Path(__file__).resolve().parent
SOURCES=(('ranged','safe'),('safe','ranged'),('safe','team'),('team','safe'),('base','safe'),('safe','safe'))
def save(p,z):atomic(p,encoded(z))
def launch(a,out,j):
    N.resource(a);out.mkdir(parents=True,exist_ok=False);save(out/'job.json',j)
    cmd=['bwrap','--die-with-parent','--unshare-pid','--unshare-net','--ro-bind','/','/','--dev','/dev','--proc','/proc','--tmpfs','/tmp','--bind',str(out),str(out),'--',sys.executable,'-u',str(HERE/'snapshot061_worker.py')]
    for k,v in (('runtime',a.runtime),('weights',a.weights),('out',out),('job',out/'job.json')):cmd+=['--'+k,str(v)]
    with (out/'worker.log').open('wb') as log:
        proc=subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,timeout=1400)
    need(proc.returncode==0,'snapshot061 worker failed '+str(out))
    z=load(out/'result.json');need(z['status']=='PASS','worker status')
    return z
def common(att,dfn):
    return dict(attacker=att,defender=dfn,enabled=[att=='safe',dfn=='safe'],first_wait=False)
def main():
    p=argparse.ArgumentParser()
    for k in ('runtime','weights','out'):p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--workers',type=int,default=12);a=p.parse_args()
    need(1<=a.workers<=min(12,len(os.sched_getaffinity(0))),'worker limit')
    a.out.mkdir(parents=True,exist_ok=False)
    atomic(a.out/'code-ref.txt',subprocess.check_output(['git','-C',str(HERE),'rev-parse','HEAD']))
    report=dict(status='FAILED_OR_PARTIAL',stage='preflight',engine=W.ENGINE,model_sha256=W.B,
        training=False,promotion=False,workers=a.workers,discoveries=[],roots=[],errors=[])
    start=time.monotonic()
    def checkpoint(stage):
        report.update(stage=stage,wall_seconds=time.monotonic()-start);save(a.out/'report.json',report)
    checkpoint('preflight')
    def phase(stage,items,fn,field):
        checkpoint(stage)
        with cf.ThreadPoolExecutor(max_workers=a.workers) as pool:
            it=iter(items);pending={};stopped=False
            def submit():
                try:item=next(it)
                except StopIteration:return
                pending[pool.submit(fn,item)]=item
            for _ in range(a.workers):submit()
            while pending:
                ready,_=cf.wait(pending,return_when=cf.FIRST_COMPLETED)
                for fut in ready:
                    item=pending.pop(fut)
                    try:report[field].append(fut.result())
                    except Exception as e:report['errors'].append(dict(stage=stage,item=item,error=repr(e)));stopped=True
                try:N.resource(a)
                except Exception as e:report['stop_reason']=repr(e);stopped=True
                checkpoint(stage)
                print('SNAPSHOT061_PROGRESS',stage,len(report[field]),'/',len(items),'errors',len(report['errors']),flush=True)
                if not stopped:
                    for _ in ready:submit()
        need(len(report[field])==len(items) and not report['errors'],'incomplete '+stage)
    try:
        N.resource(a);W.inputs(a);W.adapted_cold()
        def discover(pair):
            att,dfn=pair;name=att+'-'+dfn;out=a.out/'discovery'/name
            z=launch(a,out,dict(common(att,dfn),mode='discover',step=2))
            return dict(name=name,path=str(out),result=z,result_sha256=sha(out/'result.json'))
        phase('discovery',list(SOURCES),discover,'discoveries')
        src={x['name']:x for x in report['discoveries']}
        notes={k:lines(Path(v['path'])/'tactic-audit.jsonl') for k,v in src.items()}
        for k,v in src.items():need(sha(Path(v['path'])/'tactic-audit.jsonl')==v['result']['audit_sha256'],'discovery hash')
        roots=select_roots(notes);save(a.out/'plan.json',roots)
        def trial(r):
            source=src[r['source']];ref=Path(source['path']);old=source['result'];step=r['step']
            folder=a.out/'roots'/r['id'];folder.mkdir(parents=True)
            j=common(old['attacker'],old['defender']);n=notes[r['source']][step-1]
            print('SNAPSHOT061_ROOT',r['id'],'capture','step',step,flush=True)
            base=folder/'base';b=launch(a,base,dict(j,mode='capture',step=step,reference=str(ref)))
            need(all(b[k]==old[k] for k in ('decision_sha256','native_sha256','terminal','decisions','audit_sha256')),'discovery/capture parity')
            pkg=folder/'package';m=S.package(base,pkg)
            need(m['step']==step and m['root_side']==r['side'] and m['root_request_sha256']==r['request_sha256'],'native root identity')
            v=pack_state([j['attacker'],j['defender']],j['enabled'],n);restore_state(v);save(pkg/'policy-state.json',v)
            graph=folder/'graph';print('SNAPSHOT061_ROOT',r['id'],'graph',flush=True)
            g=launch(a,graph,dict(j,mode='graph',step=step,reference=str(base),package=str(pkg/'roots/root-0')))
            proof=S.attach_histories(pkg,graph,m)
            inventory=S.package_inventory(pkg);pin=digest(encoded(inventory));state_sha=sha(pkg/'policy-state.json')
            save(folder/'seal.json',dict(package_sha256=pin,policy_state_sha256=state_sha,inventory=inventory,root=r))
            print('SNAPSHOT061_ROOT',r['id'],'cold',flush=True)
            cold=folder/'cold';c=launch(a,cold,dict(j,mode='cold',step=step,seed=0,variant='base',root_id=r['id'],
                package=str(pkg),reference=str(base),package_sha256=pin,state_sha256=state_sha))
            need(c['executed']==b['decisions']-step+1 and c['prefix_omitted']==step-1 and c['bootstrap_actions']==0,'suffix length')
            need(c['full_tactic_plan_parity'] and c['snapshot_sha256']==r['request_sha256'] and S.package_inventory(pkg)==inventory,'root seal parity')
            return dict(**r,package=str(pkg),package_sha256=pin,policy_state_sha256=state_sha,
                        base=b,graph=g,graph_proof=proof,cold=c)
        phase('portable_roots',roots,trial,'roots')
        report['roots'].sort(key=lambda r:r['id'])
        save(a.out/'roots.json',report['roots'])
        report.update(status='SNAPSHOT061_PASS',passed_roots=len(report['roots']),
            full_suffix_parity=True,source_trajectories=len({r['source'] for r in report['roots']}),
            cold_decisions=sum(r['cold']['executed'] for r in report['roots']),
            prefix_omitted=sum(r['cold']['prefix_omitted'] for r in report['roots']),
            training_labels=0)
        checkpoint('complete');return 0
    except BaseException as e:report['error']=repr(e);checkpoint('partial');raise
if __name__=='__main__':sys.exit(main())
