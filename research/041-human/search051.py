#!/usr/bin/env python3
"""SEARCH051: alternate frozen continuation over approved SEARCH047 roots."""
import argparse
from concurrent.futures import ThreadPoolExecutor,as_completed
import fcntl
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import search046_worker as D
import continuation051 as C
import search043 as S
from replay045 import ARCHIVES
from replay042 import load
from import_human041 import atomic,digest,encoded,need,read_archive

CAMPAIGN_SHA='0afdbb74b6f6fe07af0f57f989cb2795a18b972db44622933430154bdc3b2cfe'
def signature(z):
    return [z[k] for k in ('decision_sha256','action_sha256','terminal','decisions','side_decisions')]

def reference(root,report,archive):
    need(report['status']=='BOTH_SIDES_OBSERVED','replay status')
    run=Path(report['run']).resolve()
    need(run.is_relative_to(root/'castle-replay045'),'reference location')
    rows=[json.loads(l) for l in (run/'decisions.jsonl').read_text().splitlines()]
    need(digest(encoded(rows))==report['decision_sha256'] and len(rows)==report['decisions'],'reference decisions digest')
    plan=load(archive)
    need(plan['battle_id']==report['battle_id'] and len(plan['steps'])==len(rows),'reference battle')
    for i,(x,y) in enumerate(zip(rows,plan['steps']),1):
        need(x['step']==i and x['side']==y['side'] and x['actor']==f"{y['side']}:{y['actor']%7}",'reference step')
    return run,rows

def request(run,row):
    p=run/'bridge'/f"side-{row['side']}"/f"request-{row['serial']}.json"
    raw=p.read_bytes();need(digest(raw)==row['request_sha256'],'request digest')
    q=json.loads(raw);ids=q['graph']['active_action_ids'];kinds=q['action_types']
    need(q['side']==row['side'] and q['serial']==row['serial'] and ids and len(ids)==len(set(ids)) and set(kinds)=={str(i) for i in ids} and row['chosen'] in ids,'legal coverage')
    return q

PRIOR_SHA='395e0ef92c544a409a478b08d630bf409d0aebabd819e6b17d8ab5ae1fd9cd61'
PRIOR_PATH='castle-search046/20261223-210341-3336156/report.json'

def covered(a):
    raw=(a.root/PRIOR_PATH).read_bytes()
    need(digest(raw)==PRIOR_SHA,'approved SEARCH046 report digest')
    c=json.loads(raw)
    need(c['status']=='SEARCH046_SCREEN_COMPLETE' and c['planned']==len(c['rows'])==538 and c['binary_sha256']==S.BINARIES and c['model_sha256']==D.MODEL_SHA,'approved search report')
    done=set()
    for i,j in enumerate(c['jobs']):
        records=[x for x in c['rows'] if x['root']==i]
        normal={x['action']:x['result'] for x in records if x['phase'] in ('pilot','screen')}
        repeats={x['action']:x['result'] for x in records if x['phase']=='repeat'}
        need(set(normal)==set(j['ids']) and set(repeats)==set(j['pilot']) and len(records)==len(normal)+len(repeats),'prior coverage')
        for aid,z in normal.items():verify(z,j,aid)
        for aid,z in repeats.items():
            verify(z,j,aid)
            need(signature(z)==signature(normal[aid]),'prior repeat mismatch')
        done.add((j['reference']['battle_id'],j['step'],j['sha']))
    need(len(done)==4,'prior root coverage')
    return done

def jobs(a):
    raw=a.campaign.read_bytes();need(digest(raw)==CAMPAIGN_SHA,'approved replay campaign digest')
    c=json.loads(raw);rs=c['reports']
    need(c['status']=='REPLAY045_PASS' and c['binary_sha256']==S.BINARIES and len(rs)==4,'approved campaign')
    done=covered(a)
    groups=[];skipped=0;forced=0
    for i,(name,sha) in enumerate(ARCHIVES.items()):
        out=[]
        archive=a.root/'archives'/name;need(digest(archive.read_bytes())==sha,'archive digest')
        r,t=rs[2*i:2*i+2]
        need(r['battle_id']==t['battle_id'] and r['repeat']==1 and t['repeat']==2 and signature(r)==signature(t),'repeat evidence')
        run,rows=reference(a.root,r,archive);run2,rows2=reference(a.root,t,archive)
        need(rows==rows2,'reference repeat rows')
        human=[x for x in rows if x['side']==0]
        for x in human:
            if (r['battle_id'],x['step'],x['request_sha256']) in done:
                skipped+=1;continue
            q=request(run,x);need(request(run2,x)==q,'root repeat observation')
            ids=q['graph']['active_action_ids'];kinds=q['action_types'];order=[x['chosen']]
            if len(ids)==1:
                forced+=1;continue
            for k in range(5):
                opt=sorted(i for i in ids if kinds[str(i)]==k and i not in order)
                if opt:order.append(opt[len(opt)//2])
            for aid in sorted(ids):
                if len(order)>=8:break
                if aid not in order:order.append(aid)
            out.append(dict(archive=str(archive),reference=r,step=x['step'],sha=x['request_sha256'],original=x['chosen'],ids=ids,types=kinds,pilot=order))
        groups.append(out)
    need(skipped==4 and skipped+forced+sum(map(len,groups))==75,'human root accounting')
    # Interleave the two battles, keeping chronological order within each.
    out=[g[i] for i in range(max(map(len,groups))) for g in groups if i<len(g)] if any(groups) else []
    print('SEARCH047_ROOT_ACCOUNTING',dict(recorded=75,already_screened=skipped,forced=forced,remaining=len(out)),flush=True)
    # Reconstruct roots independently and require the exact completed SEARCH047 inventory.
    raw=(a.root/'castle-search047/20261223-213907-3367929/report.json').read_bytes()
    need(digest(raw)=='85447285b054599b9a7bd190e93afd851603e9ef8f4c6fd2bc8ffde87d2fa7dd','approved SEARCH047 report digest')
    prior=json.loads(raw)
    need(prior['status']=='SEARCH047_SCREEN_COMPLETE' and prior['planned']==len(prior['rows'])==6430
         and prior['jobs']==out and prior['binary_sha256']==S.BINARIES and prior['model_sha256']==D.MODEL_SHA,'approved SEARCH047 inventory')
    return out[:a.max_roots] if a.max_roots else out

def worker(a):
    job=json.loads(a.job.read_bytes());archive=Path(job['archive'])
    run,rows=reference(a.root,job['reference'],archive);q=request(run,rows[job['step']-1])
    need(rows[job['step']-1]['side']==0 and a.action in q['graph']['active_action_ids'] and rows[job['step']-1]['request_sha256']==job['sha'],'human root')
    rt=a.runtime;binary=rt/'bin'
    os.environ['LD_LIBRARY_PATH']=str(binary)+':'+str(rt/'compat/onnxruntime')
    sys.path.insert(0,str(rt/'native-docs/research/039-native'))
    import play_native039 as P
    weight=rt/'weights.json';need(digest(weight.read_bytes())==D.MODEL_SHA,'model identity')
    td=rt/'trainer021';sys.path.insert(0,str(td))
    spec=importlib.util.spec_from_file_location('trainer021_original',td/'trainer.py')
    trainer=importlib.util.module_from_spec(spec);spec.loader.exec_module(trainer)
    trainer.sp=D.Headless();trainer.PROFILE=rt/'profile';trainer.check(td/'cases/B13')
    original=P.greedy
    P.greedy=lambda row,previous,z,tactical:C.choose(original,row,previous,z,tactical)
    try:
        z=D.run(a.slot,binary,trainer,P,load(archive),read_archive(archive),td,rows,job['step'],a.action,P.load(weight))
    finally:
        P.greedy=original
    z.update(continuation_policy=C.POLICY,continuation_margin=C.MARGIN)
    atomic(Path(z['run'])/'report.json',encoded(z))
    verify(z,job,a.action)
    need(z['continuation_policy']==C.POLICY and z['continuation_margin']==C.MARGIN,'continuation receipt')
    atomic(a.slot/'receipt.json',encoded(z))

def verify(z,j,aid):
    need(z['status']=='TERMINAL_OBSERVED' and z['battle_id']==j['reference']['battle_id'] and z['root_step']==j['step'] and z['root_request_sha256']==j['sha'] and z['root_action']==aid and z['model_sha256']==D.MODEL_SHA and z['training_labels']==0,'branch receipt identity')
    t=z['terminal'];need(t['initial_value']>0 and t['winner'] in (0,1) and t['remaining_value'][1-t['winner']]==0,'terminal proof')

def launch(a,slot,jobfile,j,aid):
    slot.mkdir()
    cmd=['bwrap','--die-with-parent','--unshare-pid','--unshare-net','--ro-bind','/','/','--dev','/dev','--proc','/proc','--tmpfs','/tmp','--bind',str(slot),str(slot),'--',sys.executable,'-u',str(Path(__file__).resolve()),'--root',str(a.root),'--runtime',str(a.runtime),'--campaign',str(a.campaign),'--slot',str(slot),'--job',str(jobfile),'--action',str(aid)]
    started=time.monotonic()
    with (slot/'worker.log').open('wb') as log:
        proc=subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,timeout=1950)
    need(proc.returncode==0,f'worker failed {slot}: inspect worker.log')
    z=json.loads((slot/'receipt.json').read_bytes());verify(z,j,aid)
    need(Path(z['run']).resolve().is_relative_to(slot),'worker output isolation')
    need(z.get('continuation_policy')==C.POLICY and z.get('continuation_margin')==C.MARGIN,'continuation identity')
    return dict(action=aid,seconds=time.monotonic()-started,result=z)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('root','runtime','campaign'):p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--slot',type=Path);p.add_argument('--job',type=Path);p.add_argument('--action',type=int)
    p.add_argument('--all',action='store_true',help='screen remaining legal actions after repeat gate')
    p.add_argument('--max-roots',type=int,default=0,help='0: all remaining roots; positive: bounded prefix')
    a=p.parse_args()
    for name in ('root','runtime','campaign'):setattr(a,name,getattr(a,name).resolve())
    if a.slot is not None:worker(a);return 0
    need(a.max_roots>=0,'max-roots range')
    need(shutil.which('bwrap'),'bwrap missing')
    need({k:digest((a.runtime/'bin'/k).read_bytes()) for k in S.BINARIES}==S.BINARIES,'engine identity')
    for k in ('OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS'):os.environ[k]='1'
    base=a.root/'castle-search051';base.mkdir(exist_ok=True)
    need(not (base/'STOP').exists(),'SEARCH051 STOP exists')
    with (a.root/'castle-dual042/campaign.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        work=jobs(a);run=base/(time.strftime('%Y%m%d-%H%M%S')+'-'+str(os.getpid()));run.mkdir()
        rows=[];status='FAILED_OR_INTERRUPTED';started=time.monotonic()
        planned=sum(2*len(j['pilot'])+(len(j['ids'])-len(j['pilot']) if a.all else 0) for j in work)
        def save():
            atomic(run/'report.json',encoded(dict(status=status,jobs=work,rows=rows,planned=planned,training_labels=0,full_state_verified=False,continuation_policy=C.POLICY,continuation_margin=C.MARGIN,prior_report_sha256='85447285b054599b9a7bd190e93afd851603e9ef8f4c6fd2bc8ffde87d2fa7dd',model_sha256=D.MODEL_SHA,binary_sha256=S.BINARIES)))
        try:
            print('SEARCH051_PLAN',[(j['step'],len(j['ids'])) for j in work],planned,flush=True)
            for i,j in enumerate(work):
                jobfile=run/f'root-{i}.json';atomic(jobfile,encoded(j));refs={}
                def phase(name,actions,compare):
                    for off in range(0,len(actions),8):
                        if (base/'STOP').exists():return False
                        need(shutil.disk_usage(base).free>=100*1024**3,'disk reserve')
                        with ThreadPoolExecutor(max_workers=8) as pool:
                            fs={pool.submit(launch,a,run/f'r{i}-{name}-a{aid}',jobfile,j,aid):aid for aid in actions[off:off+8]}
                            for f in as_completed(fs):
                                row=f.result();aid=row['action'];sig=signature(row['result'])
                                if compare:need(sig==refs[aid],f'repeat mismatch {i}/{aid}')
                                else:refs[aid]=sig
                                row.update(root=i,phase=name);rows.append(row);save()
                                elapsed=time.monotonic()-started
                                print('SEARCH051_PROGRESS',len(rows),'/',planned,'root',i,'action',aid,'losses',row['result']['terminal']['loss_pct'],'elapsed_s',round(elapsed,1),'eta_s',round(elapsed/len(rows)*(planned-len(rows)),1),flush=True)
                    return True
                if not phase('pilot',j['pilot'],False) or not phase('repeat',j['pilot'],True):
                    status='STOP_REQUESTED';break
                if a.all and not phase('screen',[x for x in sorted(j['ids']) if x not in refs],False):
                    status='STOP_REQUESTED';break
            else:status='SEARCH051_SCREEN_COMPLETE' if a.all else 'SEARCH051_PILOT_PASS'
        finally:
            save();print('SEARCH051_SUMMARY',run/'report.json',status,flush=True)
    return 0
if __name__=='__main__':raise SystemExit(main())
