#!/usr/bin/env python3
"""Audit the restricted in-place rollback probe and all R13 replay controls."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import tempfile
import client049
from checkpoint049 import atomic, encoded

RECEIPT='identity=1 world=1 battle=1 units=1 rng=1 proof=1 derived=1\n'
KINDS=('battle','units','randomizer')

def need(ok,msg):
    if not ok:raise ValueError(msg)

def audit(folder,snapshots):
    need({p.name for p in folder.iterdir() if p.is_dir()}=={'1','2','3'},'live probe coverage')
    rows=[]
    for current in (2,3):
        p=folder/str(current);source=current-1
        need((p/'receipt.txt').read_text()==f'LIVE_MATCH {source} {current}\n','live receipt')
        need((p/'world.bin').read_bytes()==(folder/str(source)/'world.bin').read_bytes(),'world mismatch')
        item=dict(source=source,current=current,comparisons={})
        for prefix,ref in [('rewound',source),('returned',current)]:
            need((p/(prefix+'.txt')).read_text()==RECEIPT,'live comparison receipt')
            for kind in KINDS:
                raw=(p/f'{prefix}-{kind}.bin').read_bytes()
                expected=(snapshots/str(ref)/f'{kind}.bin').read_bytes()
                need(raw and raw==expected,f'live {prefix} {kind} mismatch')
                item['comparisons'][f'{prefix}-{kind}']=dict(sha256=hashlib.sha256(raw).hexdigest(),bytes=len(raw))
        need(item['comparisons']['rewound-units']!=item['comparisons']['returned-units'],'live unit states identical')
        rows.append(item)
    return rows

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('root','bin','archive'):p.add_argument('--'+key,type=Path,required=True)
    a=p.parse_args()
    root=a.root.resolve();base=root/'castle-live049';base.mkdir(exist_ok=True)
    session=Path(tempfile.mkdtemp(prefix='r15-',dir=base))
    old=os.environ.get('VCMI_LIVE049_DIR')
    previous=root/'castle-client049'
    existing=set(previous.iterdir()) if previous.exists() else set()
    report=dict(status='FAILED_OR_INTERRUPTED',training_labels=0,live_restore_verified=False,ui_rewind_verified=False,scope='same_round_temporary_server_state_only')
    print('LIVE049_SESSION',session,flush=True)
    try:
        os.environ['VCMI_LIVE049_DIR']=str(session)
        need(client049.main()==0,'R13 controls failed')
        created=set(previous.iterdir())-existing
        need(len(created)==1,'ambiguous client session')
        raw=(created.pop()/'report.json').read_bytes()
        client=json.loads(raw)
        need(client['status']=='CLIENT049_PASS' and client['human_decisions']==42,'client controls')
        control=Path(client['control_session'])
        report.update(client_sha256=hashlib.sha256(raw).hexdigest(),binary_sha256=client['binary_sha256'],control_session=str(control))
        rows=audit(session,control/'snapshots')
        report.update(status='LIVE049_PASS',temporary_inplace_verified=True,rows=rows,comparisons=12)
    except Exception as e:
        report['error']=repr(e);raise
    finally:
        if old is None:os.environ.pop('VCMI_LIVE049_DIR',None)
        else:os.environ['VCMI_LIVE049_DIR']=old
        atomic(session/'report.json',encoded(report))
        print('LIVE049_SUMMARY',session/'report.json',report['status'],flush=True)
    return 0
if __name__=='__main__':raise SystemExit(main())
