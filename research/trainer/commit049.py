#!/usr/bin/env python3
"""R18 prefix replay then one committed alternate action; stop at next AI request."""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import time
import sys
import hashlib
from checkpoint049 import verify_build, ARCHIVE_SHA, atomic, encoded
from client049 import unit_rows
from preview049 import visual_rows
import native_replay042 as N

# Verified R17 report, source1 alternative at host17, first repeat.
REFERENCE_SHA='cb318fdd75d230897b92016aed4d96db40c3592d046fe8effb7a02dac0be7486'
REFERENCE={
    'post-battle.bin':(628,'5b4edd55ee569cd4a7cdd7c8f14594eb8d7b9d450496380e5adc4137e6427492'),
    'post-units.bin':(812,'91db022b7045014d33526662f0a7763d5799455e867b6f49289fa4f0d424ae6e'),
    'post-randomizer.bin':(2670,'a84bd339a29f5437af1fd5d08376f20dcbf29c0747eea428e58f78521f569dec'),
    'next-battle.bin':(628,'da77f101e50a4d3852c5b2335f819a41c8d80056ff478d8774f3efc724e1323c'),
    'next-units.bin':(812,'91db022b7045014d33526662f0a7763d5799455e867b6f49289fa4f0d424ae6e'),
    'next-randomizer.bin':(2670,'a84bd339a29f5437af1fd5d08376f20dcbf29c0747eea428e58f78521f569dec'),
}
RECEIPT='identity=1 world=1 battle=1 units=1 rng=1 proof=1 derived=1\n'
DEFEND="ACTION {BattleAction: side '0', stackNumber '6', actionType '7', actionSubtype '-1', target {}} valid=1"
def need(ok,msg):
    if not ok:raise ValueError(msg)
def descriptor(raw):
    return len(raw),hashlib.sha256(raw).hexdigest()

def expected_prefix(raw):
    rows=N.events(raw)
    indices=[i for i,line in enumerate(rows) if line.startswith('ACTION ')]
    need(len(indices)==72,'reference actions')
    first=rows[indices[0]]
    need("stackNumber '6', actionType '6'" in first and "stackNumber '13', actionType '8'" in rows[indices[1]],'reference opening')
    return rows[:indices[2]]+[DEFEND+' | '+first.split(' | ',1)[1]]

def audit(session):
    snapshots=session/'snapshots';p=snapshots/'3';live=session/'live'/'3';preview=session/'preview'
    need((live/'commit-receipt.txt').read_text()=='COMMITTED 3 TO 1\n','server commit receipt')
    need((live/'committed.txt').read_text()==RECEIPT,'server state receipt')
    need((p/'accepted.txt').read_text()=='1\n','alternate native action acceptance')
    need((preview/'commit-request.txt').read_text()=='COMMIT 1 DEFEND\n' and (preview/'rewound-render.txt').read_text()=='RENDERED 1\n','client commit receipt')
    need((preview/'source-active.txt').read_text()==(preview/'rewound-active.txt').read_text()=='6\n','client actor')
    proof=unit_rows((snapshots/'1'/'units.txt').read_text().splitlines())
    need(len(proof)==14 and unit_rows((preview/'rewound-units.txt').read_text().splitlines())==proof,'client restored units')
    need(visual_rows((preview/'source-visual.txt').read_text(),proof)==visual_rows((preview/'rewound-visual.txt').read_text(),proof),'client sprite roundtrip')
    root={}
    for kind in ('battle','units','randomizer'):
        raw=(live/f'committed-{kind}.bin').read_bytes()
        need(raw==(snapshots/'1'/f'{kind}.bin').read_bytes(),'committed root mismatch '+kind)
        root[kind]=descriptor(raw)
    actual={name:descriptor((p/name).read_bytes()) for name in REFERENCE}
    # Preserve all observed descriptors even on mismatch.
    atomic(session/'comparison.json',encoded(dict(expected=REFERENCE,actual=actual,root=root)))
    need(actual==REFERENCE,'alternate post/next shadow mismatch')
    lines=(p/'next.txt').read_text().splitlines()
    need(lines[0]=='1 13' and len(unit_rows(lines[1:]))==14,'next decision')
    return dict(root=root,post_next=actual,round=1,active=13)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('root','bin','archive'):p.add_argument('--'+key,type=Path,required=True)
    a=p.parse_args();root=a.root.resolve();binary=a.bin.resolve()/'vcmiclient';archive=a.archive.resolve()
    target=root/'castle-commit049';target.mkdir(exist_ok=True)
    session=Path(tempfile.mkdtemp(prefix='r18-',dir=target))
    for name in ('snapshots','live','preview','bridge','bin'):(session/name).mkdir()
    print('COMMIT049_SESSION',session,flush=True)
    report=dict(status='FAILED_OR_INTERRUPTED',training_labels=0,terminal=False,scope='one_committed_alternative_action',full_state_verified=False,ui_rewind_verified=False,reference_sha256=REFERENCE_SHA)
    proc=None;old={};bp=session/'battle';bridge=session/'bridge'
    try:
        report['binary_sha256']=verify_build(binary.parent)
        need(N.digest(archive.read_bytes())==ARCHIVE_SHA,'archive identity')
        data=N.read_archive(archive);plan=N.load(archive)
        prefix=expected_prefix(data['battle/actions.txt']);original=prefix[:-1]
        ai=[x for x in plan['steps'] if x['side']==1]
        need(ai[0]['step']==2,'first opponent step')
        atomic(session/'human-moves.txt',N.human_moves(plan))
        td=root/'trainer021';spec=importlib.util.spec_from_file_location('trainer021_original',td/'trainer.py')
        trainer=importlib.util.module_from_spec(spec);spec.loader.exec_module(trainer);trainer.sp=N.ProcessAPI()
        launch=session/'bin'
        for item in binary.parent.iterdir():(launch/item.name).symlink_to(item)
        settings={'VCMI_CASTLE_NATIVE':bridge,'VCMI_REPLAY042_HUMAN':session/'human-moves.txt',
                  'VCMI_CHECKPOINT049_DIR':session/'snapshots','VCMI_LIVE049_DIR':session/'live',
                  'VCMI_PREVIEW049_DIR':session/'preview','VCMI_COMMIT049_DIR':session}
        for key,val in settings.items():
            old[key]=os.environ.get(key);os.environ[key]=str(val)
        proc=trainer.start('B13','MMAI',bp,cases=td/'cases',b=launch)
        replied=False;deadline=time.monotonic()+120
        while time.monotonic()<deadline:
            need(proc.poll() is None,'client exited before commit')
            observed=N.events((bp/'actions.txt').read_bytes()) if (bp/'actions.txt').exists() else []
            N.check_prefix(prefix,observed)
            req=bridge/'request-1.json'
            if not replied and req.exists():
                raw=req.read_bytes()
                if len([x for x in observed if x.startswith('ACTION ')])<1:
                    time.sleep(.025);continue
                q=json.loads(raw);step=ai[0]
                need(N.digest(raw)==step['ai_request_sha256'] and q['serial']==1 and q['side']==1,'first graph identity')
                need(q['graph']['active_action_ids']==step['legal_ids'] and step['chosen'] in step['legal_ids'],'first action legality')
                need((bp/'castle-initial.txt').read_bytes()==data['battle/castle-initial.txt'],'initial proof')
                atomic(bridge/'reply-1.txt',(str(step['chosen'])+'\n').encode());replied=True
            if (bridge/'request-2.json').exists() and (session/'snapshots'/'3'/'next.txt').exists():
                need(replied and observed==prefix,'committed action log')
                q=json.loads((bridge/'request-2.json').read_bytes())
                ids=q['graph']['active_action_ids']
                need(q['serial']==2 and q['side']==1 and ids and len(ids)==len(set(ids)),'new AI request')
                checks=audit(session)
                report.update(status='COMMIT049_PASS',original_actions=2,alternate_actions=1,first_graph_matches=1,
                              next_ai_request_sha256=N.digest((bridge/'request-2.json').read_bytes()),next_legal_actions=len(ids),
                              checks=checks,server_commit_verified=True,next_decision_verified=True)
                break
            time.sleep(.025)
        need(report['status']=='COMMIT049_PASS','commit timeout')
    except Exception as e:
        report['error']=repr(e);raise
    finally:
        if proc is not None:N.stop_group(proc)
        for key,val in old.items():
            if val is None:os.environ.pop(key,None)
            else:os.environ[key]=val
        atomic(session/'report.json',encoded(report))
        print('COMMIT049_SUMMARY',session/'report.json',report['status'],flush=True)
    return 0
if __name__=='__main__':raise SystemExit(main())
