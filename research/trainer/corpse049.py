#!/usr/bin/env python3
"""R24 temporary native preview across a dead marksman stack."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import tempfile
import live049
from client049 import unit_rows
from checkpoint049 import atomic, encoded

def need(ok,msg):
    if not ok:raise ValueError(msg)

def visual_rows(text,units):
    result={}
    for line in text.splitlines():
        uid,pos,x,y,count,hp,facing,dead,amount=map(int,line.split())
        need(uid not in result and uid in units and facing in (0,1),'visual identity')
        side,n,hexpos,first,total=units[uid]
        need((pos,count,hp)==(hexpos,n,total) and count>=0,'visual data mismatch')
        need(dead==int(count==0) and amount==int(count>0),'corpse layer or amount box mismatch')
        result[uid]=(pos,x,y,count,hp,facing,dead,amount)
    need(set(result)==set(units),'visual coverage')
    return result

def audit(folder,snapshots):
    need((folder/'receipt.txt').read_text()=='CLIENT_CORPSE_MATCH 9 11\n','preview receipt')
    need((folder/'done').read_text().strip()=='2','render completion')
    groups={}
    for label,step in [('source',9),('current',11),('rewound',9),('returned',11)]:
        proof=unit_rows((folder/(label+'-units.txt')).read_text().splitlines())
        expected=unit_rows((snapshots/str(step)/'units.txt').read_text().splitlines())
        need(proof==expected and len(proof)==14,'preview unit mismatch '+label)
        actor=int((folder/(label+'-active.txt')).read_text())
        rnd,expected_actor=map(int,(snapshots/str(step)/'before.txt').read_text().splitlines()[0].split())
        need(rnd==1 and actor==expected_actor,'preview active mismatch '+label)
        visual=visual_rows((folder/(label+'-visual.txt')).read_text(),proof)
        groups[label]=dict(step=step,actor=actor,units=proof,visual=visual)
    need(groups['source']==groups['rewound'] and groups['current']==groups['returned'],'preview roundtrip mismatch')
    moved=[uid for uid,row in groups['source']['visual'].items() if row[0]!=groups['current']['visual'][uid][0]]
    resurrected=[uid for uid,row in groups['source']['visual'].items() if row[3]>0 and groups['current']['visual'][uid][3]==0]
    need(resurrected==[1],'expected marksmen death and restoration')
    need(all(groups['source']['visual'][uid][1:3]!=groups['current']['visual'][uid][1:3] for uid in moved),'no visual movement')
    for label,num in [('rewound',1),('returned',2)]:
        need((folder/(label+'-render.txt')).read_text()==f'RENDERED {num}\n','render receipt')
    return groups,moved

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('root','bin','archive'):p.add_argument('--'+key,type=Path,required=True)
    a=p.parse_args();root=a.root.resolve()
    target=root/'castle-preview049';target.mkdir(exist_ok=True)
    session=Path(tempfile.mkdtemp(prefix='r24-',dir=target))
    prior=root/'castle-live049';before=set(prior.iterdir()) if prior.exists() else set()
    report=dict(status='FAILED_OR_INTERRUPTED',training_labels=0,live_restore_verified=False,ui_rewind_verified=False,scope='temporary_client_corpse_preview')
    old=os.environ.get('VCMI_PREVIEW049_DIR')
    print('PREVIEW049_SESSION',session,flush=True)
    try:
        os.environ['VCMI_PREVIEW049_DIR']=str(session)
        need(live049.main()==0,'R15 controls failed')
        created=set(prior.iterdir())-before
        need(len(created)==1,'ambiguous live session')
        raw=(created.pop()/'report.json').read_bytes();control=json.loads(raw)
        need(control['status']=='LIVE049_PASS' and control['comparisons']==12,'R15 control receipt')
        snapshots=Path(control['control_session'])/'snapshots'
        groups,moved=audit(session,snapshots)
        report.update(status='CORPSE049_PASS',temporary_client_preview_verified=True,
                      rendered_frames=2,unit_observations=56,moved_units=moved,restored_unit=1,groups=groups,
                      live_report_sha256=hashlib.sha256(raw).hexdigest(),binary_sha256=control['binary_sha256'])
    except Exception as e:
        report['error']=repr(e);raise
    finally:
        if old is None:os.environ.pop('VCMI_PREVIEW049_DIR',None)
        else:os.environ['VCMI_PREVIEW049_DIR']=old
        atomic(session/'report.json',encoded(report))
        print('PREVIEW049_SUMMARY',session/'report.json',report['status'],flush=True)
    return 0
if __name__=='__main__':raise SystemExit(main())
