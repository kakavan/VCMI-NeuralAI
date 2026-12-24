#!/usr/bin/env python3
"""Resume SEARCH051 in a new session, retaining audited prior rows."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import fcntl
import json
import os
from pathlib import Path
import shutil
import time

import search051 as S
from resume051 import phases, validate_rows

ORIGIN = '20261224-021259-3725115'
ORIGIN_SHA = 'a4cf8295ed4689280ee426abaec2b5beb426d99d7ad94af966e7be0c133c0ff3'
PRIOR_SHA = '85447285b054599b9a7bd190e93afd851603e9ef8f4c6fd2bc8ffde87d2fa7dd'
RESERVE = 100 * 1024**3


def identity(report, jobs, planned):
    S.need(report['jobs'] == jobs and report['planned'] == planned, 'resume inventory mismatch')
    S.need(report['status'] in ('FAILED_OR_INTERRUPTED','STOP_REQUESTED','SEARCH051_SCREEN_COMPLETE'), 'resume status')
    S.need(report['binary_sha256'] == S.S.BINARIES and report['model_sha256'] == S.D.MODEL_SHA and report['prior_report_sha256'] == PRIOR_SHA, 'resume provenance')
    S.need(report['continuation_policy'] == S.C.POLICY and report['continuation_margin'] == S.C.MARGIN and report['training_labels'] == 0 and report['full_state_verified'] is False, 'resume policy')


def audit_saved(base, row, job, values):
    z = row['result']; aid = row['action']; i = row['root']; phase = row['phase']
    S.verify(z, job, aid)
    S.need(z['continuation_policy'] == S.C.POLICY and z['continuation_margin'] == S.C.MARGIN and z['full_state_verified'] is False, 'saved policy')
    run = Path(z['run'])
    S.need(run.is_absolute() and run.resolve() == run and run.is_relative_to(base), 'saved run location')
    parts = run.relative_to(base).parts
    S.need(len(parts) == 4 and parts[1] == f'r{i}-{phase}-a{aid}' and parts[2] == 'castle-search046', 'saved slot identity')
    slot = run.parent.parent
    S.need(json.loads((slot/'receipt.json').read_bytes()) == z and json.loads((run/'report.json').read_bytes()) == z, 'saved receipt mismatch')
    S.need(json.loads((slot.parent/f'root-{i}.json').read_bytes()) == job, 'saved job mismatch')
    records = [json.loads(l) for l in (run/'decisions.jsonl').read_text().splitlines()]
    S.need(len(records) == z['decisions'] == z['matched_decisions'] and S.digest(S.encoded(records)) == z['decision_sha256'], 'saved decisions digest')
    S.need(all(r['step'] == k for k,r in enumerate(records,1)), 'saved decision sequence')
    root = records[job['step']-1]
    S.need(root['chosen'] == aid and root['request_sha256'] == job['sha'] and root['side'] == 0, 'saved root choice')
    sent = [(r['side'],r['serial'],r['chosen']) for r in records]
    S.need([sum(r[0] == side for r in sent) for side in (0,1)] == z['side_decisions'], 'saved side counts')
    raw, actions = S.D.check_actions(run/'battle',run/'bridge',sent)
    S.need(len(actions) == len(records) and S.digest(S.encoded(actions)) == z['action_sha256'], 'saved action digest')
    S.need(S.D.terminal(run/'battle',values) == z['terminal'], 'saved terminal mismatch')


def read_saved(base, path, jobs, planned):
    origin = base/ORIGIN/'report.json'
    raw = origin.read_bytes(); S.need(S.digest(raw) == ORIGIN_SHA, 'approved original report changed')
    first = json.loads(raw); identity(first,jobs,planned)
    S.need(len(first['rows']) == 2799, 'approved original row count')
    S.need(path.is_relative_to(base) and len(path.relative_to(base).parts) == 2 and path.name == 'report.json', 'resume report location')
    raw = path.read_bytes(); report = json.loads(raw); identity(report,jobs,planned)
    rows = report['rows']
    S.need(rows[:2799] == first['rows'], 'original result prefix changed')
    if path != origin:
        S.need(report.get('resume_origin_sha256') == ORIGIN_SHA, 'resume origin identity')
    values = {}
    def verify(row, job):
        name = job['archive']
        if name not in values:
            files = S.read_archive(Path(name))
            values[name] = json.loads(files['bridge/request-1.json'])['creature_values']
        audit_saved(base,row,job,values[name])
        if (verify.count + 1) % 100 == 0:
            print('SEARCH051_RESUME_AUDIT',verify.count+1,'/',len(rows),flush=True)
        verify.count += 1
    verify.count = 0
    done = validate_rows(jobs,rows,verify,S.signature)
    S.need(len(done) == len(rows) <= planned, 'resume count')
    return rows, done, S.digest(raw)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('root','runtime','campaign','resume-from'):
        p.add_argument('--'+name,type=Path,required=True)
    a=p.parse_args()
    for name in ('root','runtime','campaign','resume_from'):
        setattr(a,name,getattr(a,name).resolve())
    a.max_roots=0; a.all=True
    S.need(shutil.which('bwrap'),'bwrap missing')
    S.need({k:S.digest((a.runtime/'bin'/k).read_bytes()) for k in S.S.BINARIES} == S.S.BINARIES,'engine identity')
    S.need(S.digest((a.runtime/'weights.json').read_bytes()) == S.D.MODEL_SHA,'model identity')
    for k in ('OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS'):os.environ[k]='1'
    base=a.root/'castle-search051'
    S.need(not (base/'STOP').exists(),'SEARCH051 STOP exists')
    with (a.root/'castle-dual042/campaign.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        jobs=S.jobs(a);planned=sum(len(actions) for j in jobs for _,actions in phases(j))
        S.need(planned==6430,'full plan count')
        rows,done,parent_sha=read_saved(base,a.resume_from,jobs,planned)
        initial=len(rows)
        print('SEARCH051_RESUME_READY',initial,'/',planned,'remaining',planned-initial,flush=True)
        if initial==planned:return 0
        S.need(shutil.disk_usage(base).free>=RESERVE,'disk reserve')
        run=base/(time.strftime('%Y%m%d-%H%M%S')+'-resume-'+str(os.getpid()));run.mkdir()
        status='FAILED_OR_INTERRUPTED';started=time.monotonic()
        def save():
            S.atomic(run/'report.json',S.encoded(dict(status=status,jobs=jobs,rows=rows,planned=planned,training_labels=0,full_state_verified=False,continuation_policy=S.C.POLICY,continuation_margin=S.C.MARGIN,prior_report_sha256=PRIOR_SHA,model_sha256=S.D.MODEL_SHA,binary_sha256=S.S.BINARIES,resume_origin_sha256=ORIGIN_SHA,resume_from=str(a.resume_from),resume_from_sha256=parent_sha,resumed_rows=initial)))
        try:
            save()
            refs={(r['root'],r['action']):S.signature(r['result']) for r in rows if r['phase']!='repeat'}
            stopped=False
            for i,j in enumerate(jobs):
                jobfile=run/f'root-{i}.json'
                for name,actions in phases(j):
                    for off in range(0,len(actions),8):
                        pending=[aid for aid in actions[off:off+8] if (i,name,aid) not in done]
                        if not pending:continue
                        if (base/'STOP').exists():stopped=True;break
                        S.need(shutil.disk_usage(base).free>=RESERVE,'disk reserve')
                        S.atomic(jobfile,S.encoded(j))
                        with ThreadPoolExecutor(max_workers=8) as pool:
                            fs={pool.submit(S.launch,a,run/f'r{i}-{name}-a{aid}',jobfile,j,aid):aid for aid in pending}
                            for f in as_completed(fs):
                                row=f.result();aid=fs[f];S.need(row['action']==aid,'worker action identity')
                                sig=S.signature(row['result']);key=(i,aid)
                                if name=='repeat':S.need(sig==refs[key],f'repeat mismatch {i}/{aid}')
                                else:refs[key]=sig
                                row.update(root=i,phase=name);rows.append(row);done.add((i,name,aid));save()
                                elapsed=time.monotonic()-started
                                print('SEARCH051_PROGRESS',len(rows),'/',planned,'root',i,'action',aid,'losses',row['result']['terminal']['loss_pct'],'elapsed_s',round(elapsed,1),'eta_s',round(elapsed/(len(rows)-initial)*(planned-len(rows)),1),flush=True)
                        
                    if stopped:break
                if stopped:break
            if stopped:status='STOP_REQUESTED'
            else:
                S.need(len(rows)==len(done)==planned,'final coverage')
                status='SEARCH051_SCREEN_COMPLETE'
        finally:
            save();print('SEARCH051_SUMMARY',run/'report.json',status,flush=True)
    return 0

if __name__=='__main__':raise SystemExit(main())
