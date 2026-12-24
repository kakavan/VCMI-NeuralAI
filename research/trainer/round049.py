#!/usr/bin/env python3
"""R23 cross-round restore audit against pinned real historical states."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import checkpoint049 as C
import timeline049 as T
PAIRS=((20,18),(36,34),(73,72),(73,1))
ROUNDS={(20,18):(2,1),(36,34):(3,2),(73,72):(7,6),(73,1):(7,1)}
TIMELINE_SHA='c636ef84021c30d72e00948048064fdd614f317b71a91bf7f7d275c7d68bc01c'
def need(ok,msg):
    if not ok:raise ValueError(msg)
def audit(folder,snapshots):
    rows=[]
    for current,source in PAIRS:
        p=folder/f'{current}-{source}'
        stages=(p/'stages.txt').read_text().splitlines()
        rounds=ROUNDS[current,source]
        need(stages[:6]==['decode_current','decode_target',f'rounds {rounds[0]} {rounds[1]}','apply_target_bonuses','rewound MATCH','returned MATCH'] and len(stages)==8 and stages[-1]=='PASS','native stage receipts')
        changed=int(stages[6].removeprefix('changed_bonus_nodes '))
        need(0<=changed<=15,'bonus node count')
        hashes={}
        for tag,i in [('rewound',source),('returned',current)]:
            for kind in T.KINDS:
                name=f'{tag}-{kind}.bin'
                data=(p/name).read_bytes()
                expected=(snapshots/str(i)/(kind+'.bin')).read_bytes()
                need(data==expected and data,'historical state mismatch '+name)
                hashes[name]=T.desc(data)
        rows.append(dict(current=current,source=source,current_round=rounds[0],source_round=rounds[1],changed_bonus_nodes=changed,comparisons=hashes))
    return rows
def main():
    p=argparse.ArgumentParser()
    for k in ('root','bin','archive','session'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args();root=a.root.resolve();source=a.session.resolve()
    target=root/'castle-round049';target.mkdir(exist_ok=True)
    session=Path(tempfile.mkdtemp(prefix='r23-',dir=target))
    report=dict(status='FAILED_OR_INTERRUPTED',training_labels=0,live_restore_verified=False,ui_rewind_verified=False,scope='isolated_cross_round_bonus_and_units')
    print('ROUND049_SESSION',session,flush=True)
    old={};argv=sys.argv
    try:
        need(source==root/'castle-commit049/r20-zkm68tx3','approved historical path')
        timeline=T.audit(lambda name:(source/name).read_bytes())
        need(T.digest(T.encoded(timeline))==TIMELINE_SHA,'historical inventory changed')
        report['timeline_sha256']=TIMELINE_SHA
        by_snapshot={row['snapshot']:row for row in timeline['rows']}
        for cur,src in PAIRS:
            need((by_snapshot[cur]['round'],by_snapshot[src]['round'])==ROUNDS[cur,src],'historical rounds')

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
        report.update(status='ROUND049_PASS',isolated_restore_verified=True,comparisons=24,rows=rows,control_sha256=T.digest(raw))
    except Exception as e:
        report['error']=repr(e);raise
    finally:
        sys.argv=argv
        for k,v in old.items():
            if v is None:os.environ.pop(k,None)
            else:os.environ[k]=v
        C.atomic(session/'report.json',C.encoded(report))
        print('ROUND049_SUMMARY',session/'report.json',report['status'],flush=True)
    return 0
if __name__=='__main__':raise SystemExit(main())
