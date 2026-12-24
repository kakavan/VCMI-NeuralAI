#!/usr/bin/env python3
"""R13: compare client observations with authoritative R12 snapshots; no live mutation."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import tempfile
import checkpoint049 as base

def need(ok,msg):
    if not ok:raise ValueError(msg)

def unit_rows(lines):
    out={}
    for line in lines:
        uid,side,count,pos,first,hp=map(int,line.split())
        need(uid not in out and side in (0,1) and min(count,first,hp)>=0,'invalid unit proof')
        out[uid]=(side,count,pos,first,hp)
    return out

def audit(proof,folder,rows):
    human=[r for r in rows if "side '0'" in r['action']]
    lines=proof.splitlines()
    need(len(lines)==len(human)>0,'human decision coverage')
    checks=[]
    for line,row in zip(lines,human):
        head,*units=line.split(' | ')
        rnd,actor=map(int,head.split())
        need((rnd,actor)==(row['round'],row['active']),'client round/actor mismatch at '+str(row['step']))
        actual=unit_rows(units)
        expected=unit_rows((folder/str(row['step'])/'units.txt').read_text().splitlines())
        need(actual==expected and len(actual)==row['units_observed'],'client unit mismatch at '+str(row['step']))
        checks.append(dict(step=row['step'],round=rnd,active=actor,units=len(actual)))
    return checks

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('root','bin','archive'):p.add_argument('--'+key,type=Path,required=True)
    a=p.parse_args();root=a.root.resolve()
    target=root/'castle-client049';target.mkdir(exist_ok=True)
    session=Path(tempfile.mkdtemp(prefix='r13-',dir=target))
    proof=session/'client-proof.txt'
    sessions=root/'castle-checkpoint049'
    previous=set(sessions.iterdir()) if sessions.exists() else set()
    report=dict(status='FAILED_OR_INTERRUPTED',training_labels=0,live_restore_verified=False,ui_rewind_verified=False)
    old=os.environ.get('VCMI_CLIENT049_PROOF')
    try:
        os.environ['VCMI_CLIENT049_PROOF']=str(proof)
        need(base.main()==0,'R12 control failed')
        created=set(sessions.iterdir())-previous
        need(len(created)==1,'ambiguous control session')
        control=created.pop()
        raw=(control/'report.json').read_bytes()
        data=json.loads(raw)
        need(data['status']=='CHAIN049_PASS' and data['snapshots']==72,'R12 control receipt')
        client=proof.read_bytes()
        checks=audit(client.decode(),control/'snapshots',data['rows'])
        report.update(status='CLIENT049_PASS',control_session=str(control),control_sha256=hashlib.sha256(raw).hexdigest(),
                      client_sha256=hashlib.sha256(client).hexdigest(),binary_sha256=data['binary_sha256'],
                      checks=checks,human_decisions=len(checks),unit_observations=sum(x['units'] for x in checks))
    except Exception as e:
        report['error']=repr(e);raise
    finally:
        if old is None:os.environ.pop('VCMI_CLIENT049_PROOF',None)
        else:os.environ['VCMI_CLIENT049_PROOF']=old
        base.atomic(session/'report.json',base.encoded(report))
        print('CLIENT049_SUMMARY',session/'report.json',report['status'],flush=True)
    return 0
if __name__=='__main__':raise SystemExit(main())
