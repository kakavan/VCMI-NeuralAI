#!/usr/bin/env python3
"""R1A: five fixed roots, three actions, two repeats; compare SEARCH051 terminal receipts."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import fcntl
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from types import SimpleNamespace
import search051 as S
from import_human041 import atomic,digest,encoded,need

REF='eb1816a0ee172596d1c09f8083f9e6f0d29838d384886a2ccb255703d95b2477'
ROOTS=(0,7,24,39,48)
BINARIES=('vcmiclient','vcmiserver','libvcmi.so')
def sha(p):return digest(p.read_bytes())

def schedule(report):
    need(report['status']=='SEARCH051_SCREEN_COMPLETE' and len(report['jobs'])==70 and len(report['rows'])==report['planned']==6430,'completed reference')
    need(report['model_sha256']==S.D.MODEL_SHA and report['binary_sha256']==S.S.BINARIES,'reference identity')
    index={(x['root'],x['action']):x['result'] for x in report['rows'] if x['phase'] in ('pilot','screen')}
    need(len(index)==5876,'reference coverage')
    out=[]
    for i in ROOTS:
        j=report['jobs'][i]
        acts=j['pilot'][:3]
        need(len(acts)==len(set(acts))==3 and acts[0]==j['original'],'pilot actions')
        for aid in acts:
            z=index[i,aid];S.verify(z,j,aid)
            for rep in (1,2):out.append(dict(root=i,job=j,action=aid,rep=rep,expected=S.signature(z)))
    return out

def snapshot(slot,step):
    base=slot/'snapshots';p=base/str(step)
    need({x.name for x in base.iterdir()}=={str(step)},'snapshot coverage')
    need((p/'accepted.txt').read_text()=='R1A_MATCH\n','native match receipt')
    result={}
    for k in ('battle','units','randomizer'):
        a=p/f'post-{k}.bin';b=p/f'shadow-post-{k}.bin'
        need(a.read_bytes()==b.read_bytes() and a.stat().st_size>0,'shadow native bytes '+k)
        result[k]={'sha256':sha(a),'bytes':a.stat().st_size}
    stages=(p/'shadow-stages.txt').read_text().splitlines()
    need(stages and stages[0].startswith('baseline ') and stages[-1].startswith('after_destroy ') and all(x.split()[1:]==['battle=1','units=1','proof=1','rng=1'] for x in stages),'original state isolation')
    return dict(post=result,stages=stages,root={k:sha(p/k) for k in ('world.bin','battle.bin','units.bin','randomizer.bin','derived.txt','units.txt','before.txt')})

def worker(a):
    spec=json.loads(a.job.read_bytes());j=spec['job'];snap=a.slot/'snapshots';snap.mkdir()
    job=a.slot/'original-job.json';atomic(job,encoded(j))
    os.environ['VCMI_CHECKPOINT_SEARCH_DIR']=str(snap)
    os.environ['VCMI_CHECKPOINT_SEARCH_STEP']=str(j['step'])
    S.worker(SimpleNamespace(root=a.root,runtime=a.runtime,slot=a.slot,job=job,action=spec['action']))
    z=json.loads((a.slot/'receipt.json').read_bytes())
    proof=snapshot(a.slot,j['step'])
    need(S.signature(z)==spec['expected'],'full terminal trajectory differs from SEARCH051')
    atomic(a.slot/'evidence.json',encoded(dict(root=spec['root'],step=j['step'],action=spec['action'],repeat=spec['rep'],signature=S.signature(z),snapshot=proof)))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('root','runtime','run','slot','job'):p.add_argument('--'+n,type=Path,required=n in ('root','runtime','run'))
    p.add_argument('--workers',type=int,default=4);a=p.parse_args()
    if a.slot:worker(a);return 0
    need(1<=a.workers<=8,'worker range')
    need(shutil.which('bwrap'),'bwrap missing')
    report=dict(status='FAILED_OR_INTERRUPTED',rows=[],training_labels=0,full_terminal_checkpoint_verified=False,scope='isolated one-action native restore; full prefix replay still used')
    a.run.mkdir(parents=True,exist_ok=False)
    def save():atomic(a.run/'report.json',encoded(report))
    def launch(spec):
        slot=a.run/f"r{spec['root']}-a{spec['action']}-rep{spec['rep']}";slot.mkdir()
        job=slot/'job.json';atomic(job,encoded(spec))
        cmd=['bwrap','--die-with-parent','--unshare-pid','--unshare-net','--ro-bind','/','/','--dev','/dev','--proc','/proc','--tmpfs','/tmp','--bind',str(slot),str(slot),'--',sys.executable,'-u',str(Path(__file__).resolve()),'--root',str(a.root),'--runtime',str(a.runtime),'--run',str(a.run),'--slot',str(slot),'--job',str(job)]
        start=time.monotonic()
        with (slot/'worker.log').open('wb') as log:
            proc=subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,timeout=1950)
        need(proc.returncode==0,'worker failed '+str(slot))
        row=json.loads((slot/'evidence.json').read_bytes())
        row['seconds']=time.monotonic()-start
        return row
    try:
        refs=[p for p in (a.root/'castle-search051').glob('*/report.json') if sha(p)==REF]
        need(len(refs)>=1,'approved completed SEARCH051 report missing')
        work=schedule(json.loads(refs[0].read_bytes()))
        report.update(reference_sha256=REF,planned=len(work),binary_sha256={k:sha(a.runtime/'bin'/k) for k in BINARIES})
        save()
        for k in ('OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS'):os.environ[k]='1'
        start=time.monotonic()
        with (a.root/'castle-dual042/campaign.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            for off in range(0,len(work),a.workers):
                need(shutil.disk_usage(a.run).free>=100*1024**3,'disk reserve')
                available=int(next(x.split()[1] for x in Path('/proc/meminfo').read_text().splitlines() if x.startswith('MemAvailable:')))
                need(available>=16*1024**2,'available RAM reserve (16 GiB)')
                need(not (a.run.parent/'STOP').exists(),'STOP requested')
                with ThreadPoolExecutor(max_workers=a.workers) as pool:
                    for f in as_completed([pool.submit(launch,x) for x in work[off:off+a.workers]]):
                        row=f.result();report['rows'].append(row);save()
                        elapsed=time.monotonic()-start;n=len(report['rows'])
                        print('CHECKPOINT_SEARCH_R1A',n,'/',len(work),'root',row['root'],'action',row['action'],'ETA_s',round(elapsed/n*(len(work)-n),1),flush=True)
        for i in ROOTS:
            rows=[x for x in report['rows'] if x['root']==i]
            need(len(rows)==6,'root coverage')
            # The root must be identical for all choices; before.txt includes the chosen action.
            keys=('world.bin','battle.bin','units.bin','randomizer.bin','derived.txt','units.txt')
            need(len({tuple(x['snapshot']['root'][k] for k in keys) for x in rows})==1,'same root differs across alternatives')
            for aid in {x['action'] for x in rows}:
                pair=[x for x in rows if x['action']==aid]
                need(len(pair)==2 and pair[0]['snapshot']==pair[1]['snapshot'],'repeat checkpoint proof')
        report['status']='CHECKPOINT_SEARCH_R1A_PASS'
        return 0
    except BaseException as e:
        report['error']=repr(e);raise
    finally:
        save();print('CHECKPOINT_SEARCH_R1A_SUMMARY',a.run/'report.json',report['status'],flush=True)
if __name__=='__main__':raise SystemExit(main())
