#!/usr/bin/env python3
"""R19: native continuation after commit, real human DEFEND at next prompt."""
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
from commit049 import audit as audit_commit, descriptor, DEFEND, REFERENCE_SHA, expected_prefix
from preview049 import visual_rows
import native_replay042 as N

# R17 independently verified source1 chain, host17.
REFERENCE={
    4:dict(action="{BattleAction: side '1', stackNumber '13', actionType '8', actionSubtype '-1', target {19,35,}}",active=2,blobs={
        'before-battle.bin':(628,'da77f101e50a4d3852c5b2335f819a41c8d80056ff478d8774f3efc724e1323c'),
        'before-units.bin':(812,'91db022b7045014d33526662f0a7763d5799455e867b6f49289fa4f0d424ae6e'),
        'before-randomizer.bin':(2670,'a84bd339a29f5437af1fd5d08376f20dcbf29c0747eea428e58f78521f569dec'),
        'post-battle.bin':(628,'da77f101e50a4d3852c5b2335f819a41c8d80056ff478d8774f3efc724e1323c'),
        'post-units.bin':(844,'ca82f103d28cdffa6ccc6909ae0f207ceb9c0d9a19b5d61e8c5b787620916024'),
        'post-randomizer.bin':(2697,'bfdbce806c63fbac0df1b6e108ac5867a009d5b3cd1e2f18cba4bd9fe7bfad34'),
        'next-battle.bin':(628,'495e5630516ed96083652053ee351611bb83085e78a5ef2a81098cf69e2cbc82'),
        'next-units.bin':(844,'ca82f103d28cdffa6ccc6909ae0f207ceb9c0d9a19b5d61e8c5b787620916024'),
        'next-randomizer.bin':(2697,'bfdbce806c63fbac0df1b6e108ac5867a009d5b3cd1e2f18cba4bd9fe7bfad34')}),
    5:dict(action="{BattleAction: side '0', stackNumber '2', actionType '7', actionSubtype '-1', target {}}",active=9,blobs={
        'before-battle.bin':(628,'495e5630516ed96083652053ee351611bb83085e78a5ef2a81098cf69e2cbc82'),
        'before-units.bin':(844,'ca82f103d28cdffa6ccc6909ae0f207ceb9c0d9a19b5d61e8c5b787620916024'),
        'before-randomizer.bin':(2697,'bfdbce806c63fbac0df1b6e108ac5867a009d5b3cd1e2f18cba4bd9fe7bfad34'),
        'post-battle.bin':(728,'5f63568992993a186e4d7509d8e1f4b8444fcbd688d1a1360304abe3849bebe8'),
        'post-units.bin':(849,'c87b8eb59e4a699c4d40eb7bf5ecca93364160590ac7e02242a6b4a5ff4f3507'),
        'post-randomizer.bin':(2697,'bfdbce806c63fbac0df1b6e108ac5867a009d5b3cd1e2f18cba4bd9fe7bfad34'),
        'next-battle.bin':(728,'3ad1f02aca334b2910bc06a6053976576ef6684c3163dc95d29bddd5a3e6fff5'),
        'next-units.bin':(849,'c87b8eb59e4a699c4d40eb7bf5ecca93364160590ac7e02242a6b4a5ff4f3507'),
        'next-randomizer.bin':(2697,'bfdbce806c63fbac0df1b6e108ac5867a009d5b3cd1e2f18cba4bd9fe7bfad34')}),
}
SECOND_REQUEST='9f8dfa322df9e2803346bac9cfa43dda0837fde3e4bf9dc1cc406cefca42c51c'
def need(ok,msg):
    if not ok:raise ValueError(msg)
def audit_step(session,step):
    p=session/'snapshots'/str(step);ref=REFERENCE[step]
    need((p/'accepted.txt').read_text()=='1\n','native acceptance')
    need((p/'before.txt').read_text().splitlines()[1]==ref['action'],'native action mismatch')
    actual={name:descriptor((p/name.removeprefix('before-')).read_bytes() if name.startswith('before-') else (p/name).read_bytes()) for name in ref['blobs']}
    atomic(session/f'comparison-{step}.json',encoded(dict(expected=ref['blobs'],actual=actual)))
    need(actual==ref['blobs'],'continuation state mismatch')
    lines=(p/'next.txt').read_text().splitlines()
    need(lines[0]==f"1 {ref['active']}" and len(unit_rows(lines[1:]))==14,'next actor')
    return actual
def audit_handoff(session):
    lines=(session/'human-handoff.txt').read_text().splitlines()
    expected=(session/'snapshots'/'4'/'next.txt').read_text().splitlines()
    need(lines[0]==expected[0]=='1 2' and unit_rows(lines[1:])==unit_rows(expected[1:]) and len(unit_rows(lines[1:]))==14,'human handoff state')
    return dict(round=1,active=2,units=14)
def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('root','bin','archive'):p.add_argument('--'+key,type=Path,required=True)
    a=p.parse_args();root=a.root.resolve();binary=a.bin.resolve()/'vcmiclient';archive=a.archive.resolve()
    target=root/'castle-commit049';target.mkdir(exist_ok=True)
    session=Path(tempfile.mkdtemp(prefix='r19-',dir=target))
    for name in ('snapshots','live','preview','bridge','bin'):(session/name).mkdir()
    print('COMMIT049_SESSION',session,flush=True)
    report=dict(status='FAILED_OR_INTERRUPTED',training_labels=0,terminal=False,scope='commit_then_enemy_then_manual_defend',full_state_verified=False,ui_rewind_verified=False,reference_sha256=REFERENCE_SHA)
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
                  'VCMI_PREVIEW049_DIR':session/'preview','VCMI_COMMIT049_DIR':session,'VCMI_CONTINUE049_DIR':session}
        for key,val in settings.items():
            old[key]=os.environ.get(key);os.environ[key]=str(val)
        proc=trainer.start('B13','MMAI',bp,cases=td/'cases',b=launch)
        replied=False;continued=False;announced=False;deadline=time.monotonic()+180
        while time.monotonic()<deadline:
            need(proc.poll() is None,'client exited before commit')
            observed=N.events((bp/'actions.txt').read_bytes()) if (bp/'actions.txt').exists() else []
            N.check_prefix(prefix,observed[:len(prefix)])
            if not continued:need(len(observed)<=len(prefix),'unexpected pre-continuation event')
            else:
                tail=[x.split(' | ',1)[0] for x in observed[len(prefix):] if x.startswith('ACTION ')]
                allowed=['ACTION '+REFERENCE[i]['action']+' valid=1' for i in (4,5)]
                N.check_prefix(allowed,tail)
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
            if not continued and (bridge/'request-2.json').exists() and (session/'snapshots'/'3'/'next.txt').exists():
                need(replied and observed==prefix,'committed action log')
                raw=(bridge/'request-2.json').read_bytes();q=json.loads(raw)
                ids=q['graph']['active_action_ids']
                need(N.digest(raw)==SECOND_REQUEST and q['serial']==2 and q['side']==1 and ai[0]['chosen']==973 and 973 in ids,'second AI request identity or legality')
                report['commit_checks']=audit_commit(session)
                report['second_request_sha256']=N.digest(raw)
                atomic(bridge/'reply-2.txt',b'973\n');continued=True
            if continued and not announced and (session/'human-handoff.txt').exists() and (session/'snapshots'/'4'/'next.txt').exists():
                report['enemy_action']=audit_step(session,4)
                report['handoff']=audit_handoff(session)
                print('CONTINUE049_HUMAN_READY: royal griffins, press DEFEND once (not WAIT).',flush=True)
                announced=True;deadline=time.monotonic()+90
            if announced and (bridge/'request-3.json').exists() and (session/'snapshots'/'5'/'next.txt').exists():
                need(tail==allowed,'continuation accepted action log')
                report['human_action']=audit_step(session,5)
                raw=(bridge/'request-3.json').read_bytes();q=json.loads(raw)
                ids=q['graph']['active_action_ids']
                need(q['serial']==3 and q['side']==1 and ids and len(ids)==len(set(ids)),'third AI request')
                report.update(status='CONTINUE049_PASS',original_actions=2,alternate_actions=3,
                              manual_human_action_verified=True,next_ai_request_sha256=N.digest(raw),next_legal_actions=len(ids))
                break
            time.sleep(.025)
        need(report['status']=='CONTINUE049_PASS','continuation timeout')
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
