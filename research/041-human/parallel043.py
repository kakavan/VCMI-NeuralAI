#!/usr/bin/env python3
"""SEARCH043 parallel isolation benchmark. No new training labels."""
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
import dual042 as D
import search043 as S
from branch042 import setup
from import_human041 import atomic,digest,encoded,need

ACTIONS=(973,1040,479,346,351,352,405,412)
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
    need(a.action in ACTIONS,'benchmark action')
    z=D.run(a.slot,binary,trainer,P,P.load(weight),plan,files,{str(a.action):a.action},str(a.action),1,td)
    S.verify_result(z,a.action)
    atomic(a.slot/'receipt.json',encoded(z))

def launch(a,slot,aid):
    slot.mkdir()
    cmd=['bwrap','--die-with-parent','--unshare-pid','--unshare-net','--ro-bind','/','/','--dev','/dev','--proc','/proc','--tmpfs','/tmp','--bind',str(slot),str(slot),'--',sys.executable,'-u',str(Path(__file__).resolve()),'--root',str(a.root),'--runtime',str(a.runtime),'--archive',str(a.archive),'--slot',str(slot),'--action',str(aid)]
    started=time.monotonic()
    with (slot/'worker.log').open('wb') as log:
        proc=subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,timeout=1950)
    need(proc.returncode==0,f'worker failed {slot}: inspect worker.log')
    z=json.loads((slot/'receipt.json').read_bytes());S.verify_result(z,aid)
    need(Path(z['run']).resolve().is_relative_to(slot),'worker output isolation')
    return dict(action=aid,seconds=time.monotonic()-started,result=z)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('root','runtime','archive'):p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--slot',type=Path);p.add_argument('--action',type=int)
    a=p.parse_args()
    for name in ('root','runtime','archive'):setattr(a,name,getattr(a,name).resolve())
    if a.slot is not None:
        worker(a);return 0
    need(shutil.which('bwrap'),'bwrap missing')
    need({k:digest((a.runtime/'bin'/k).read_bytes()) for k in S.BINARIES}==S.BINARIES,'engine identity')
    need(shutil.disk_usage(a.root).free>=100*1024**3,'disk reserve')
    need(set(ACTIONS)<=set(json.loads(setup(a.archive)[1]['bridge/request-1.json'])['graph']['active_action_ids']),'legal actions')
    for k in ('OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS'):os.environ[k]='1'
    base=a.root/'castle-search043-parallel';base.mkdir(exist_ok=True)
    with (a.root/'castle-dual042/campaign.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        run=base/time.strftime('%Y%m%d-%H%M%S');run.mkdir()
        # Verify namespace creation before attempting an engine launch.
        subprocess.run(['bwrap','--die-with-parent','--unshare-pid','--unshare-net','--ro-bind','/','/','--dev','/dev','--proc','/proc','--tmpfs','/tmp','--','/usr/bin/true'],check=True)
        reference={};phases=[];status='FAILED_OR_INTERRUPTED'
        try:
            for width in (1,4,8):
                need(shutil.disk_usage(a.root).free>=100*1024**3,'disk reserve')
                print('PARALLEL043_BEGIN',width,flush=True)
                started=time.monotonic();rows=[]
                with ThreadPoolExecutor(max_workers=width) as pool:
                    jobs={pool.submit(launch,a,run/f'w{width}-a{aid}',aid):aid for aid in ACTIONS}
                    for future in as_completed(jobs):
                        row=future.result();aid=row['action'];sig=signature(row['result'])
                        if width==1:reference[aid]=sig
                        else:need(sig==reference[aid],f'parallel trajectory mismatch {width}/{aid}')
                        rows.append(row);print('PARALLEL043_ACTION',width,aid,len(rows),'/',len(ACTIONS),flush=True)
                elapsed=time.monotonic()-started
                phases.append(dict(width=width,seconds=elapsed,battles_per_hour=len(rows)*3600/elapsed,speedup=(phases[0]['seconds']/elapsed if phases else 1),rows=rows))
                print('PARALLEL043_PHASE',width,round(elapsed,2),round(phases[-1]['speedup'],2),flush=True)
                atomic(run/'report.json',encoded(dict(status=status,phases=phases,training_labels=0)))
            status='PARALLEL_PILOT_PASS'
        finally:
            atomic(run/'report.json',encoded(dict(status=status,phases=phases,training_labels=0)))
            print('PARALLEL043_SUMMARY',run/'report.json',status,flush=True)
    return 0
if __name__=='__main__':raise SystemExit(main())
