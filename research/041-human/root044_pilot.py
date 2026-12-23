#!/usr/bin/env python3
"""ROOT044 isolated later-root pilot, eight workers, repeated observed continuations."""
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
import root044 as D
import search043 as S
from branch042 import setup
from import_human041 import atomic,digest,encoded,need

ROOT_STEP=4
def signature(z):
    return [z[k] for k in ('decision_sha256','action_sha256','terminal','decisions')]

def worker(a):
    plan,files,_,_,_=setup(a.archive)
    rt=a.runtime;binary=rt/'bin'
    os.environ['LD_LIBRARY_PATH']=str(binary)+':'+str(rt/'compat/onnxruntime')
    sys.path.insert(0,str(rt/'native-docs/research/039-native'))
    import play_native039 as P
    weight=rt/'weights.json';need(digest(weight.read_bytes())==D.MODEL_SHA,'model identity')
    td=rt/'trainer021';sys.path.insert(0,str(td))
    spec=importlib.util.spec_from_file_location('trainer021_original',td/'trainer.py')
    trainer=importlib.util.module_from_spec(spec);spec.loader.exec_module(trainer)
    trainer.sp=D.Headless();trainer.PROFILE=rt/'profile';trainer.check(td/'cases/B13')
    raw=files['bridge/request-2.json'];q=json.loads(raw)
    need(a.action in q['graph']['active_action_ids'],'legal root action')
    z=D.run(a.slot,binary,trainer,P,P.load(weight),plan,files,{str(a.action):a.action},str(a.action),1,td,ROOT_STEP)
    verify(z,a.action,digest(raw))
    atomic(a.slot/'receipt.json',encoded(z))

def launch(a,slot,aid):
    slot.mkdir()
    cmd=['bwrap','--die-with-parent','--unshare-pid','--unshare-net','--ro-bind','/','/','--dev','/dev','--proc','/proc','--tmpfs','/tmp','--bind',str(slot),str(slot),'--',sys.executable,'-u',str(Path(__file__).resolve()),'--root',str(a.root),'--runtime',str(a.runtime),'--archive',str(a.archive),'--slot',str(slot),'--action',str(aid)]
    started=time.monotonic()
    with (slot/'worker.log').open('wb') as log:
        proc=subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,timeout=1950)
    need(proc.returncode==0,f'worker failed {slot}: inspect worker.log')
    z=json.loads((slot/'receipt.json').read_bytes());verify(z,aid,a.root_sha)
    need(Path(z['run']).resolve().is_relative_to(slot),'worker output isolation')
    return dict(action=aid,seconds=time.monotonic()-started,result=z)


def verify(z,aid,root_sha):
    need(z['status']=='TERMINAL_OBSERVED' and z['mode']==str(aid) and z['repeat']==1 and z['root_step']==ROOT_STEP and z['root_request_sha256']==root_sha and z['model_sha256']==D.MODEL_SHA,'later-root receipt mismatch')
    need(z['training_labels']==0 and z['decisions']>ROOT_STEP,'terminal proof')

def select(plan,q):
    ids=q['graph']['active_action_ids'];kinds=q['action_types']
    need(ids and len(ids)==len(set(ids)) and set(kinds)=={str(i) for i in ids},'legal coverage')
    control=plan['steps'][ROOT_STEP-1]['chosen']
    need(control in ids,'control legality')
    order=[control]
    for k in (0,1,2,3,4):
        options=sorted(i for i in ids if kinds[str(i)]==k and i not in order)
        if options:order.append(options[len(options)//2])
    rest=[i for i in sorted(ids) if i not in order]
    for i in rest:
        if len(order)>=8:break
        order.append(i)
    return order

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('root','runtime','archive'):p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--slot',type=Path);p.add_argument('--action',type=int)
    p.add_argument('--all',action='store_true',help='after repeated pilot, screen remaining actions at step4')
    a=p.parse_args()
    for name in ('root','runtime','archive'):setattr(a,name,getattr(a,name).resolve())
    if a.slot is not None:worker(a);return 0
    need(shutil.which('bwrap'),'bwrap missing')
    need({k:digest((a.runtime/'bin'/k).read_bytes()) for k in S.BINARIES}==S.BINARIES,'engine identity')
    plan,files,_,_,_=setup(a.archive)
    raw=files['bridge/request-2.json'];a.root_sha=digest(raw);q=json.loads(raw)
    need(plan['steps'][3]['ai_request_sha256']==a.root_sha,'step4 archive identity')
    ids=q['graph']['active_action_ids'];order=select(plan,q)
    for k in ('OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS'):os.environ[k]='1'
    base=a.root/'castle-root044';base.mkdir(exist_ok=True)
    need(not (base/'STOP').exists(),'ROOT044 STOP exists')
    with (a.root/'castle-dual042/campaign.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        run=base/time.strftime('%Y%m%d-%H%M%S');run.mkdir()
        reference={};rows=[];status='FAILED_OR_INTERRUPTED';started=time.monotonic()
        def save():
            atomic(run/'report.json',encoded(dict(status=status,battle_id=plan['battle_id'],root_step=ROOT_STEP,root_request_sha256=a.root_sha,legal_count=len(ids),pilot_actions=order,all_requested=a.all,model_sha256=D.MODEL_SHA,binary_sha256=S.BINARIES,training_labels=0,full_state_verified=False,rows=rows)))
        def phase(name,actions,width,compare):
            # Bounded batches permit STOP between at most eight in-flight battles.
            for off in range(0,len(actions),width):
                need(not (base/'STOP').exists(),'STOP_REQUESTED')
                need(shutil.disk_usage(base).free>=100*1024**3,'disk reserve')
                chunk=actions[off:off+width]
                with ThreadPoolExecutor(max_workers=width) as pool:
                    jobs={pool.submit(launch,a,run/f'{name}-a{aid}',aid):aid for aid in chunk}
                    for future in as_completed(jobs):
                        row=future.result();aid=row['action'];sig=signature(row['result'])
                        row['phase']=name
                        if compare:need(sig==reference[aid],f'later-root repeat mismatch {aid}')
                        else:reference[aid]=sig
                        rows.append(row);save()
                        print('ROOT044_PROGRESS',name,len(rows),'action',aid,'losses',row['result']['terminal']['loss_pct'],'elapsed_s',round(time.monotonic()-started,1),flush=True)
        try:
            print('ROOT044_PLAN',ROOT_STEP,len(ids),'legal',order,flush=True)
            phase('control',[order[0]],1,False)
            phase('pilot',order[1:],8,False)
            phase('repeat',order,8,True)
            if a.all:
                phase('screen',[i for i in sorted(ids) if i not in order],8,False)
                status='ROOT044_SCREEN_COMPLETE'
            else:status='ROOT044_PILOT_PASS'
        finally:
            save();print('ROOT044_SUMMARY',run/'report.json',status,flush=True)
    return 0
if __name__=='__main__':raise SystemExit(main())
