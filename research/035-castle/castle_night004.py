#!/usr/bin/env python3
"""Bounded Castle collection supervisor; never trains or promotes weights."""
import argparse
from collections import Counter
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import time

GIB = 1024**3
FIRST = 350019
HERE = Path(__file__).resolve().parent


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def dump(path, obj):
    tmp = path.with_suffix(path.suffix + '.tmp')
    with tmp.open('w') as f:
        json.dump(obj, f, indent=2, allow_nan=False)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)
    fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def load(path):
    return json.loads(path.read_text())


def reserve(cursor):
    n = load(cursor)['next_seed'] if cursor.exists() else FIRST
    require(type(n) is int and n >= FIRST and (n-FIRST)%8 == 0, 'bad seed cursor')
    dump(cursor, {'next_seed': n+8})
    return n


def validate(report, start, commit):
    require(report['status']=='CASTLE_POLICY_COLLECTION_COMPLETE' and report['original_data_unchanged'] is True, 'batch rejected')
    require(report['faction']=='castle' and report['training'] is False and report['task_commit']==commit, 'batch identity')
    seeds = set(range(start, start+8))
    lanes = report['lanes']
    require(len(lanes)==8 and {r['seed'] for r in lanes}==seeds and all(r['status']=='PASS' for r in lanes), 'lane coverage')
    rows = {r['case']:r for r in report['rows']}
    require(len(rows)==len(report['rows']), 'duplicate case')
    for r in rows.values():
        require(r['seed'] in seeds and r['status']=='PASS' and r['returncode']==0 and not any(r[k] for k in ('timeout','leftover_group','forced_cleanup','group_present_after_cleanup')), 'worker gate')
        require(r['initial_values']==[500,500] and r['loss_pct']==[100*(a-b)/a for a,b in zip(r['initial_values'],r['final_values'])], 'loss arithmetic')
        require([r['left'],r['right']]==report['policy_plan'][str(r['seed'])], 'policy pair')
    for s in seeds:
        a,b = (rows[f'{s}-{tag}'] for tag in ('baseline','control'))
        require(all(a[k]==b[k] for k in ('winner','decisions','final_values','initial_graph_sha256')), 'control summary')
    roots=report['roots']; keys=set(); hashes=set(); types=Counter()
    for r in roots:
        key=(r['seed'],r['turn']); side=r['side']; outcomes=r['outcomes']
        require(key not in keys and r['seed'] in seeds and side in (0,1) and r['complete'] is True, 'root gate')
        keys.add(key); hashes.add(r['root_sha256'])
        require(r['policies']==report['policy_plan'][str(r['seed'])], 'root policies')
        require(len(outcomes)==len(r['actions'])==len(set(r['actions'])) and {o['action'] for o in outcomes}==set(r['actions']) and r['baseline_action'] in r['actions'], 'action coverage')
        for o in outcomes:
            q=rows[o['case']]
            expected=f"{r['seed']}-baseline" if o['action']==r['baseline_action'] else f"{r['seed']}-t{r['turn']}-a{o['action']}"
            require(o['case']==expected and q['seed']==r['seed'] and o['side']==side and o['turn']==r['turn'] and o['winner']==q['winner'] and o['terminal_loss_pct']==[q['loss_pct'][side],q['loss_pct'][1-side]], 'outcome join')
            require(o['action_type'] in range(5), 'action type'); types[str(o['action_type'])]+=1
    require(all({r['side'] for r in roots if r['seed']==s}=={0,1} for s in seeds), 'root sides')
    return dict(battles=len(rows),decisions=sum(sum(r['decisions']) for r in rows.values()),roots=len(roots),actions=sum(types.values()),types=dict(types),root_hashes=sorted(hashes))


def archive(batch, dest, report):
    # Compact audit bundle: raw full trajectories remain in batch directories.
    paths={batch/n for n in ('report.json','scenario.json','knowledge.json')}
    for r in report['rows']:
        case=batch/f"seed-{r['seed']}"/r['case']
        paths.add(case/'supervisor.json')
        for name in ('decisions.jsonl','result.json','terminal-0.json','terminal-1.json'):
            paths.add(case/'battle'/name)
    for r in report['roots']:
        paths.add(batch/f"seed-{r['seed']}"/f"{r['seed']}-baseline"/'battle'/f"graph-{r['turn']:04d}.json.gz")
    tmp=dest.with_suffix('.tmp')
    with tarfile.open(tmp,'w:gz',compresslevel=3) as tar:
        for p in sorted(paths):
            require(p.is_file() and not p.is_symlink() and p.resolve().is_relative_to(batch.resolve()), 'missing/unsafe evidence '+str(p))
            tar.add(p,arcname=str(p.relative_to(batch)),recursive=False)
    with tarfile.open(tmp,'r:gz') as tar:
        require(set(tar.getnames())=={str(p.relative_to(batch)) for p in paths}, 'archive inventory')
        for member in tar:
            require(tar.extractfile(member).read()==(batch/member.name).read_bytes(), 'archive content')
    os.replace(tmp,dest)
    with dest.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def main():
    p=argparse.ArgumentParser(); p.add_argument('--root',type=Path,required=True); p.add_argument('--hours',type=float,default=8); p.add_argument('--batches',type=int,default=0); p.add_argument('--cleanup-slots',action='store_true'); a=p.parse_args()
    require(0<a.hours<=48 and a.batches>=0,'invalid limits')
    root=a.root.resolve(); store=root/'data/factions/castle'; base=store/'counterfactuals'; state=store/'night004'; state.mkdir(parents=True,exist_ok=True)
    commit=subprocess.check_output(['git','-C',str(HERE),'rev-parse','HEAD'],text=True).strip()
    with (state/'night.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        cursor=state/'next-seed.json'
        require(cursor.exists() or not any(base.glob('CASTLE-004-*')), 'existing batches without cursor; inspect before restart')
        session=time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+'-'+str(os.getpid()); out=state/session; out.mkdir()
        summary=dict(schema=1,session=session,task_commit=commit,status='RUNNING',batches=[],totals=dict(battles=0,decisions=0,roots=0,actions=0),training=False)
        started=time.monotonic(); hashes=set(); types=Counter(); rc=0
        dump(out/'summary.json',summary)
        try:
            while True:
                if (state/'STOP').exists(): summary['status']='STOP_REQUESTED'; break
                if time.monotonic()-started>=a.hours*3600 or (a.batches and len(summary['batches'])>=a.batches): summary['status']='LIMIT_REACHED'; break
                if shutil.disk_usage(state).free<100*GIB: summary['status']='DISK_RESERVE'; break
                n=reserve(cursor); run_id=f'{session}-{n}'; batch=base/f'CASTLE-004-{run_id}'
                entry=dict(first_seed=n,batch=str(batch),status='RUNNING'); summary['batches'].append(entry); dump(out/'summary.json',summary)
                t=time.monotonic(); print('NIGHT_BATCH_BEGIN',len(summary['batches']),n,n+7,flush=True)
                proc=subprocess.run([sys.executable,'-u',str(HERE/'castle_pilot004.py'),'--root',str(root),'--first-seed',str(n),'--run-id',run_id])
                require(proc.returncode==0, f'batch failed rc={proc.returncode}: {batch}')
                report=load(batch/'report.json'); metrics=validate(report,n,commit)
                dest=out/f'batch-{n}.tar.gz'; sha=archive(batch,dest,report)
                hashes.update(metrics.pop('root_hashes')); types.update(metrics.pop('types'))
                for k,v in metrics.items(): summary['totals'][k]+=v
                entry.update(status='PASS',elapsed_seconds=time.monotonic()-t,archive=dest.name,sha256=sha,**metrics)
                summary['unique_root_graphs']=len(hashes); summary['actions_by_type']=dict(types); dump(out/'summary.json',summary)
                if a.cleanup_slots:
                    for seed in range(n,n+8):
                        lane=batch/f'seed-{seed}'; slot=lane/'private-data'
                        require(slot.is_dir() and not slot.is_symlink() and slot.resolve().parent==lane.resolve() and lane.resolve().parent==batch.resolve(), 'unsafe slot cleanup')
                        shutil.rmtree(slot)
                    entry['private_slots_removed']=True; dump(out/'summary.json',summary)
                elapsed=time.monotonic()-started; remaining=max(0,a.hours*3600-elapsed)
                print('NIGHT_BATCH_PASS',n,summary['totals'],'unique',len(hashes),'remaining_budget_min',round(remaining/60,1),'free_GiB',round(shutil.disk_usage(state).free/GIB,1),flush=True)
        except (Exception, KeyboardInterrupt) as e:
            summary.update(status='FAILED',error=repr(e)); rc=1
            if summary['batches'] and summary['batches'][-1]['status']=='RUNNING': summary['batches'][-1]['status']='FAILED'
            print('NIGHT_FAILED',repr(e),flush=True)
        finally:
            summary['elapsed_seconds']=time.monotonic()-started; dump(out/'summary.json',summary)
            # Small morning bundle; per-batch audit archives and full raw data stay on disk.
            final=out/'morning.tar.gz'; tmp=out/'morning.tmp'
            with tarfile.open(tmp,'w:gz',compresslevel=3) as tar:
                tar.add(out/'summary.json',arcname='summary.json')
                for entry in summary['batches']:
                    report=Path(entry['batch'])/'report.json'
                    if report.is_file(): tar.add(report,arcname=f"batch-{entry['first_seed']}/report.json")
            os.replace(tmp,final)
            print('NIGHT_END',summary['status'],summary['totals'],'ARCHIVE',final,flush=True)
        return rc


if __name__=='__main__': raise SystemExit(main())
