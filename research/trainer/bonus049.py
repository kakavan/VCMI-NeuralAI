#!/usr/bin/env python3
"""R22 audit real historical state pairs without changing the saved battle."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import checkpoint049 as C
import timeline049 as T
PAIRS=((5,1),(13,11),(15,13))
TIMELINE_SHA='c636ef84021c30d72e00948048064fdd614f317b71a91bf7f7d275c7d68bc01c'
def need(ok,msg):
    if not ok:raise ValueError(msg)
def audit(folder,snapshots):
    rows=[]
    for current,source in PAIRS:
        p=folder/f'{current}-{source}'
        stages=(p/'stages.txt').read_text().splitlines()
        need(stages[:5]==['decode_current','decode_target','apply_target_bonuses','rewound MATCH','returned MATCH'] and len(stages)==7 and stages[-1]=='PASS','native stage receipts')
        changed=int(stages[5].removeprefix('changed_bonus_nodes '))
        need(0<=changed<=15,'bonus node count')
        hashes={}
        for tag,i in [('rewound',source),('returned',current)]:
            for kind in T.KINDS:
                name=f'{tag}-{kind}.bin'
                data=(p/name).read_bytes()
                expected=(snapshots/str(i)/(kind+'.bin')).read_bytes()
                need(data==expected and data,'historical state mismatch '+name)
                hashes[name]=T.desc(data)
        rows.append(dict(current=current,source=source,changed_bonus_nodes=changed,comparisons=hashes))
    need(rows[0]['changed_bonus_nodes']>0,'defense bonus was not changed')
    return rows
def main():
    p=argparse.ArgumentParser()
    for k in ('root','bin','archive','session'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args();root=a.root.resolve();source=a.session.resolve()
    target=root/'castle-bonus049';target.mkdir(exist_ok=True)
    session=Path(tempfile.mkdtemp(prefix='r22-',dir=target))
    report=dict(status='FAILED_OR_INTERRUPTED',training_labels=0,live_restore_verified=False,ui_rewind_verified=False,scope='isolated_same_round_bonus_and_units')
    print('BONUS049_SESSION',session,flush=True)
    old={};argv=sys.argv
    try:
        need(source==root/'castle-commit049/r20-zkm68tx3','approved historical path')
        timeline=T.audit(lambda name:(source/name).read_bytes())
        need(T.digest(T.encoded(timeline))==TIMELINE_SHA,'historical inventory changed')
        report['timeline_sha256']=TIMELINE_SHA
        report['binary_sha256']=C.verify_build(a.bin.resolve())
        prior=root/'castle-checkpoint049';existing=set(prior.iterdir()) if prior.exists() else set()
        for k,v in {'VCMI_BONUS049_DIR':session,'VCMI_BONUS049_SOURCE':source/'snapshots'}.items():
            old[k]=os.environ.get(k);os.environ[k]=str(v)
        sys.argv=[argv[0],'--root',str(root),'--bin',str(a.bin),'--archive',str(a.archive)]
        need(C.main()==0,'original replay control failed')
        created=set(prior.iterdir())-existing
        need(len(created)==1,'ambiguous control session')
        raw=(created.pop()/'report.json').read_bytes()
        control=json.loads(raw)
        need(control['status']=='CHAIN049_PASS' and control['snapshots']==72,'original control')
        rows=audit(session,source/'snapshots')
        report.update(status='BONUS049_PASS',isolated_restore_verified=True,comparisons=18,rows=rows,control_sha256=T.digest(raw))
    except Exception as e:
        report['error']=repr(e);raise
    finally:
        sys.argv=argv
        for k,v in old.items():
            if v is None:os.environ.pop(k,None)
            else:os.environ[k]=v
        C.atomic(session/'report.json',C.encoded(report))
        print('BONUS049_SUMMARY',session/'report.json',report['status'],flush=True)
    return 0
if __name__=='__main__':raise SystemExit(main())
