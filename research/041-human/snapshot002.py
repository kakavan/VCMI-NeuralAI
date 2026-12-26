#!/usr/bin/env python3
"""SNAPSHOT002: matched replay/restore throughput and concurrent reseed repeatability."""
import argparse,collections,concurrent.futures as cf,hashlib,os,statistics,sys,time
from pathlib import Path
import snapshot001 as S
import snapshot001_worker as W
from import_human041 import need,digest,encoded,atomic
from prepare_roots_r1b import load,sha
ROOT_REPORT='6f815ef2c3aad6c78bd800e13d7ab3f01aa7f704dc7f6648be08847ab1c58a8c'
LEVELS=(4,8,12)
REPEATS=3
COLD_KEYS=('executed','decision_sha256','native_sha256','terminal','root_post','pre_action_rng')
SEED_KEYS=COLD_KEYS+('reseed','roll')
def save(p,z):atomic(p,encoded(z))
def memory():
    return int(next(l.split()[1] for l in Path('/proc/meminfo').read_text().splitlines() if l.startswith('MemAvailable:')))
def prepare(source):
    need(sha(source/'report.json')==ROOT_REPORT,'SNAPSHOT001 approved report')
    report=load(source/'report.json')
    need(report['status']=='SNAPSHOT001_PASS' and report['completed_cold']==40 and report['passed_roots']==5,'approved coverage')
    need(report['engine']==W.ENGINE and report['model_sha256']==W.B,'source runtime')
    cases=[];packages={}
    for r in report['roots']:
        folder=source/r['id'];pkg=folder/'package';m=r['manifest'];src=pkg/'roots/root-0'
        need(load(src/'manifest.json')==m,'root manifest')
        inventory=S.package_inventory(pkg)
        need(digest(encoded(inventory))==r['package_sha256'],'source package pin')
        packages[str(pkg)]=r['package_sha256']
        for k,v in m['files'].items():need(sha(src/k)==v['sha256'] and (src/k).stat().st_size==v['bytes'],'root file')
        for k,v in load(pkg/'histories.json').items():need(sha(pkg/'histories'/k)==v,'history pin')
        for variant in ('base','alternative'):
            refdir=folder/variant;ref=load(refdir/'result.json');rows=load(refdir/'decisions.json')
            need(ref['status']=='PASS' and digest(encoded(rows))==r[variant]['decision_sha256']==ref['decision_sha256'],'reference decisions')
            need(ref['terminal']==r[variant]['terminal'] and ref['snapshot']==r[variant]['snapshot'],'reference result')
            need(rows[m['step']-1]['request_sha256']==m['root_request_sha256'] and rows[m['step']-1]['chosen']==r['actions'][variant],'root/action')
            need(sha(refdir/'root-request.json')==m['root_request_sha256'],'root request')
            reference_events=W.source_events((refdir/'battle/actions.txt').read_bytes())
            need(digest(encoded(reference_events))==ref['native_sha256'],'reference full events')
            indexes=[i for i,l in enumerate(reference_events) if l.startswith('ACTION ')]
            need(len(indexes)==len(rows),'reference event count')
            need(reference_events[indexes[m['step']-1]:]==(refdir/'suffix-actions.txt').read_text().splitlines(),'reference suffix')
            seedrows=[x for x in r['cold'] if x['variant']==variant]
            need(len(seedrows)==4,'prior cold count')
            for old in seedrows:
                need(old['snapshot_sha256']==m['root_request_sha256'] and old['action']==r['actions'][variant],'prior cold identity')
            expected={s:next(x for x in seedrows if x['seed']==s) for s in (0,*W.SEEDS)}
            cases.append(dict(id=r['id']+'-'+variant,root_id=r['id'],variant=variant,step=m['step'],first_wait=r['first_wait'],
                action=r['actions'][variant],reference=str(refdir),package=str(pkg),
                root_request_sha256=m['root_request_sha256'],reference_decisions=len(rows),
                reference_decision_sha256=ref['decision_sha256'],reference_native_sha256=ref['native_sha256'],terminal=ref['terminal'],
                expected=expected))
    need(len(cases)==10 and len(packages)==5,'case coverage')
    return cases,packages
def compare(c,mode,z,seed=0):
    need(z['status']=='PASS','trial status')
    if mode=='replay':
        need(seed==0 and z['decisions']==c['reference_decisions'],'replay length')
        need(z['decision_sha256']==c['reference_decision_sha256'] and z['native_sha256']==c['reference_native_sha256'] and z['terminal']==c['terminal'],'replay parity')
    else:
        old=c['expected'][seed]
        for k in (SEED_KEYS if seed else COLD_KEYS):need(z[k]==old[k],'restore differs '+k)
        need(z['bootstrap_actions']==0 and z['prefix_omitted']==c['step']-1 and z['snapshot_sha256']==c['root_request_sha256'],'restore identity')
def stats(rows,wall):
    times=[x['process_wall_seconds'] for x in rows]
    return dict(trials=len(rows),wall_seconds=wall,battles_per_min=60*len(rows)/wall,
        decisions=sum(x['executed_decisions'] for x in rows),prefix_omitted=sum(x['prefix_omitted'] for x in rows),
        median_lane_seconds=statistics.median(times),max_lane_seconds=max(times),
        min_mem_available_kib=min(x['mem_available_kib'] for x in rows))
def main():
    p=argparse.ArgumentParser()
    for k in ('runtime','weights','source','out'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=False)
    report=dict(status='FAILED_OR_PARTIAL',stage='preflight',source_report_sha256=ROOT_REPORT,
        engine=W.ENGINE,model_sha256=W.B,levels=LEVELS,repeats=REPEATS,stages=[],training=False,promotion=False,
        scope='five approved native packages; identical unseeded full trajectories, no capture in replay; seeded concurrency against prior cold receipts, not seeded warm/cold parity')
    def checkpoint(stage):report['stage']=stage;save(a.out/'report.json',report)
    checkpoint('preflight')
    started=time.monotonic()
    try:
        need(len(os.sched_getaffinity(0))>=max(LEVELS),'12 logical CPUs required')
        W.inputs(a);W.adapted_cold()
        cases,packages=prepare(a.source)
        save(a.out/'cases.json',cases)
        def run_stage(workers,mode,seeded=False):
            a.workers=workers;S.resources(a)
            label=f'{workers:02d}-{mode}'+('-seeded' if seeded else '')
            dest=a.out/label;dest.mkdir()
            # Same balanced order at every worker count; each of the ten cases three times.
            work=[(c,seed,i) for i,seed in enumerate((W.SEEDS[0],W.SEEDS[1],W.SEEDS[0]) if seeded else (0,)*REPEATS,1) for c in cases]
            stage=dict(id=label,workers=workers,mode=mode,seeded=seeded,status='RUNNING',planned=len(work),rows=[],errors=[])
            report['stages'].append(stage);checkpoint(label)
            def trial(v):
                c,seed,rep=v
                S.resources(a)
                job=dict(mode=mode,root_id=c['root_id'],variant=c['variant'],step=c['step'],first_wait=c['first_wait'],
                    action=c['action'],reference=c['reference'],package=c['package'],seed=seed,repeat=rep)
                lane=dest/f"{c['id']}-s{seed}-r{rep}"
                z=S.launch(a,lane,job);compare(c,mode,z,seed)
                return dict(id=c['id'],seed=seed,repeat=rep,process_wall_seconds=z['process_wall_seconds'],
                    executed_decisions=z['executed'] if mode=='cold' else z['decisions'],prefix_omitted=z.get('prefix_omitted',0),
                    mem_available_kib=memory(),decision_sha256=z['decision_sha256'],native_sha256=z['native_sha256'],
                    result_sha256=sha(lane/'result.json'))
            begin=time.monotonic()
            # Dynamic refill; stop submitting new work after first failure, drain existing jobs.
            with cf.ThreadPoolExecutor(max_workers=workers) as pool:
                it=iter(work);pending={}
                def submit():
                    try:v=next(it)
                    except StopIteration:return
                    pending[pool.submit(trial,v)]=v
                for _ in range(workers):submit()
                while pending:
                    done,_=cf.wait(pending,return_when=cf.FIRST_COMPLETED)
                    for f in done:
                        c,seed,rep=pending.pop(f)
                        try:stage['rows'].append(f.result())
                        except Exception as e:stage['errors'].append(dict(id=c['id'],seed=seed,repeat=rep,error=repr(e)))
                    if not stage['errors']:
                        for _ in done:submit()
                    checkpoint(label)
                    n=len(stage['rows']);elapsed=time.monotonic()-begin
                    print('SNAPSHOT002_PROGRESS',label,n,'/',len(work),'errors',len(stage['errors']),'ETA_s',round(elapsed/max(1,n)*(len(work)-n),1),flush=True)
            need(not stage['errors'] and len(stage['rows'])==len(work),'stage incomplete '+label)
            stage.update(status='PASS',**stats(stage['rows'],time.monotonic()-begin))
            for path,h in packages.items():need(digest(encoded(S.package_inventory(Path(path))))==h,'package changed')
            checkpoint(label)
            print('SNAPSHOT002_STAGE_PASS',label,round(stage['wall_seconds'],2),'seconds',round(stage['battles_per_min'],2),'battles/min',flush=True)
        for workers in LEVELS:
            # Alternate execution order to reduce systematic first/second run bias.
            for mode in (('replay','cold') if workers!=8 else ('cold','replay')):
                run_stage(workers,mode)
        run_stage(12,'cold',True)
        paired=[]
        for workers in LEVELS:
            replay,cold=[next(s for s in report['stages'] if s['workers']==workers and s['mode']==mode and not s['seeded']) for mode in ('replay','cold')]
            need(replay['decisions']==cold['decisions']+cold['prefix_omitted'],'matched total actions')
            paired.append(dict(workers=workers,replay_seconds=replay['wall_seconds'],restore_seconds=cold['wall_seconds'],
                speedup=replay['wall_seconds']/cold['wall_seconds'],restore_battles_per_min=cold['battles_per_min'],
                skipped=cold['prefix_omitted']))
        report['comparison']=paired
        report.update(status='SNAPSHOT002_PASS',completed=sum(s['trials'] for s in report['stages']),
            fastest_tested_workers=max(paired,key=lambda v:v['restore_battles_per_min'])['workers'])
        return 0
    except BaseException as e:report['error']=repr(e);raise
    finally:
        report['wall_seconds']=time.monotonic()-started;checkpoint('complete' if report['status']=='SNAPSHOT002_PASS' else 'partial')
        print('SNAPSHOT002_SUMMARY',report['status'],report.get('completed',0),'/210',flush=True)
if __name__=='__main__':sys.exit(main())
