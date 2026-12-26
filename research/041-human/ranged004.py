#!/usr/bin/env python3
"""RANGED004: cross-play of base/RAID/RANGED/TEAM as attacker and defender."""
import argparse,concurrent.futures as cf,os,subprocess,sys,time
from pathlib import Path
import snapshot001 as S
import snapshot001_worker as W
import snapshot003 as N
import ranged001_worker as RW
from ranged004_pair import POLICIES,TACTICS,summarize
from import_human041 import atomic,encoded,digest,need
from prepare_roots_r1b import load,sha
HERE=Path(__file__).resolve().parent
SEEDS=tuple(range(993101,993117))
CELLS=tuple((a,d) for a in POLICIES for d in POLICIES)
TOTAL=len(CELLS)*len(SEEDS)
PREVIOUS='58a4d5d8b2488194a4265c0e7563d3be5a5460f8569062c8ca8504e881d38c54'
PREVIOUS_SEED=990101
SAME=('executed','decision_sha256','native_sha256','terminal','pre_action_rng')
MAX_ERRORS=8
def save(p,z):atomic(p,encoded(z))
def regression_cells():
    """Cells RANGED001 already played: (attacker, defender) -> its lane name."""
    out={('base','base'):f'control-side-1-s{PREVIOUS_SEED}'}
    for p in TACTICS:
        out[p,'base']=f'{p}-side0-s{PREVIOUS_SEED}'
        out['base',p]=f'{p}-side1-s{PREVIOUS_SEED}'
    return out
def make_job(r,attacker,defender,seed,action):
    return dict(root_id=r['id'],action=action,seed=seed,policy='greedy005',step=r['step'],package=r['package'],
        contract=r['contract'],contract_sha256=r['contract_sha256'],root_request_sha256=r['root_request_sha256'],
        attacker=attacker,defender=defender)
def lane_name(j):return f"a-{j['attacker']}_d-{j['defender']}-s{j['seed']}"
def launch(a,out,j):
    out.mkdir(parents=True,exist_ok=False);save(out/'job.json',j)
    cmd=['bwrap','--die-with-parent','--unshare-pid','--unshare-net','--ro-bind','/','/','--dev','/dev','--proc','/proc','--tmpfs','/tmp','--bind',str(out),str(out),'--',sys.executable,'-u',str(HERE/'ranged004_worker.py')]
    for k,v in (('runtime',a.runtime),('weights',a.weights),('out',out),('job',out/'job.json')):cmd+=['--'+k,str(v)]
    start=time.monotonic()
    with (out/'worker.log').open('wb') as log:
        proc=subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,timeout=1400)
    need(proc.returncode==0,'battle worker failed '+str(out))
    z=load(out/'result.json')
    need(z['status']=='PASS' and all(z[k]==j[k] for k in ('root_id','action','seed','policy','contract_sha256','attacker','defender')),'battle identity')
    need(z['bootstrap_actions']==0 and z['prefix_omitted']==0 and z['snapshot_sha256']==j['root_request_sha256'],'initial snapshot identity')
    return dict(z,process_wall_seconds=time.monotonic()-start,result_sha256=sha(out/'result.json'),lane=str(out.relative_to(a.out)))
def failure(j,out,e):
    log=out/'worker.log'
    capped=log.is_file() and b'seeded suffix exceeded cap' in log.read_bytes()
    return dict(job=j,capped=capped,error=repr(e))
def main():
    p=argparse.ArgumentParser()
    for k in ('runtime','weights','source','previous','out'):p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--workers',type=int,default=12);a=p.parse_args()
    need(1<=a.workers<=min(12,len(os.sched_getaffinity(0))),'worker limit')
    a.out.mkdir(parents=True,exist_ok=False)
    report=dict(status='FAILED_OR_PARTIAL',stage='preflight',training=False,promotion=False,
        scope='equal native B13 Castle armies, both sides frozen TACTIC002 B, scripted tactic cross-play',
        engine=W.ENGINE,model_sha256=W.B,seeds=SEEDS,policies=POLICIES,workers=a.workers,
        planned=TOTAL,regression=[],battles=[],errors=[])
    start=time.monotonic()
    def checkpoint(stage):report['stage']=stage;save(a.out/'report.json',report)
    checkpoint('preflight')
    try:
        S.resources(a);W.inputs(a);W.adapted_cold()
        need(sha(a.previous/'report.json')==PREVIOUS,'approved RANGED001 report')
        previous={z['lane']:z for z in load(a.previous/'report.json')['battles']}
        roots,cases,packages=N.seal(a)
        r=next(r for r in roots if r['id']=='early-1');need(r['step']==1 and r['side']==0,'initial root')
        # The first decision belongs to the attacker.
        initial={p:RW.first_action(a.runtime,a.weights,Path(r['package']),'control' if p=='base' else p,-1 if p=='base' else 0) for p in POLICIES}
        need(initial['base']['chosen']==r['baseline'],'original root policy')
        need(initial['raid']['reason']=='raid_wait' and initial['ranged']['reason']=='raid_wait' and initial['team']['reason']=='tempo_wait','opening waits')
        save(a.out/'initial-policy.json',initial)
        checkpoint('regression')
        def regress(item):
            (att,dfn),old_name=item
            old=previous['battles/'+old_name]
            need(sha(a.previous/old['lane']/'result.json')==old['result_sha256'],'previous result digest')
            j=make_job(r,att,dfn,PREVIOUS_SEED,initial[att]['chosen'])
            z=launch(a,a.out/'regression'/lane_name(j),j)
            for k in SAME:need(z[k]==old[k],f'RANGED001 parity {att}/{dfn}: {k}')
            return dict(attacker=att,defender=dfn,reference=old_name,decision_sha256=z['decision_sha256'],status='PASS')
        with cf.ThreadPoolExecutor(max_workers=min(7,a.workers)) as pool:
            report['regression']=list(pool.map(regress,regression_cells().items()))
        print('RANGED004_REGRESSION_PASS',len(report['regression']),flush=True)
        jobs=[make_job(r,att,dfn,seed,initial[att]['chosen']) for seed in SEEDS for att,dfn in CELLS]
        save(a.out/'plan.json',jobs);need(len(jobs)==TOTAL,'schedule')
        def phase(items,name,limit):
            checkpoint(name)
            with cf.ThreadPoolExecutor(max_workers=a.workers) as pool:
                it=iter(items);pending={}
                def submit():
                    try:j=next(it)
                    except StopIteration:return
                    lane=a.out/'battles'/lane_name(j)
                    pending[pool.submit(launch,a,lane,j)]=(j,lane)
                for _ in range(a.workers):submit()
                while pending:
                    ready,_=cf.wait(pending,return_when=cf.FIRST_COMPLETED)
                    for f in ready:
                        j,lane=pending.pop(f)
                        try:report['battles'].append(f.result())
                        except Exception as e:report['errors'].append(failure(j,lane,e))
                    checkpoint(name)
                    print('RANGED004_PROGRESS',len(report['battles']),'/',TOTAL,'errors',len(report['errors']),flush=True)
                    if len(report['errors'])<=limit:
                        for _ in ready:submit()
            need(len(report['errors'])<=limit,'too many battle failures')
        # One battle of every cell first; any failure there stops the run.
        phase(jobs[:len(CELLS)],'smoke',0)
        for z in report['battles']:
            for s,name in enumerate((z['attacker'],z['defender'])):
                reasons=z['metrics'][str(s)]['reasons']
                need(name=='base' or set(reasons)-{'base_opponent','base_control'},'tactic did not act: '+name)
        S.resources(a);phase(jobs[len(CELLS):],'battles',MAX_ERRORS)
        for seed in SEEDS:
            need(len({z['pre_action_rng'] for z in report['battles'] if z['seed']==seed})<=1,'paired initial seed state')
        save(a.out/'paired-summary.json',summarize(report['battles'],SEEDS))
        for path,h in packages.items():need(digest(encoded(S.package_inventory(Path(path))))==h,'source package changed')
        report['executed']=sum(z['executed'] for z in report['battles'])
        report['status']='RANGED004_PASS' if len(report['battles'])==TOTAL else 'RANGED004_INCOMPLETE'
        return int(report['status']!='RANGED004_PASS')
    except BaseException as e:report['error']=repr(e);raise
    finally:
        report['wall_seconds']=time.monotonic()-start;checkpoint('complete' if report['status']=='RANGED004_PASS' else 'partial')
        print('RANGED004_SUMMARY',report['status'],len(report['battles']),'/',TOTAL,flush=True)
if __name__=='__main__':sys.exit(main())
