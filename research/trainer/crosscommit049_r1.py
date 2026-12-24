#!/usr/bin/env python3
"""R26 cross-round commit; repeat historical melee and stop at next AI request."""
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
from viewround049 import visual_rows
import native_replay042 as N

REFERENCE_SHA='e8050c19d56c676f55a2c78785c64a1024388bd06d24292e448f6b5c1e7522d8'
EXPECTED_NEXT={'battle':{'bytes':528,'sha256':'b4c16e0409c94f412cf4bf74580e1e5794b0fbb7f9ee60e36fc682b0907a1d02'},'units':{'bytes':917,'sha256':'b139146ae12a4d253e2900d5e4b22af4d0ac62227c15e47a4d8b97156ba4056f'},'randomizer':{'bytes':2698,'sha256':'98346f2654eab0d51ea16c14def497f1d940a20595c05f9dffc646135431eb1b'}}
RECEIPT='identity=1 world=1 battle=1 units=1 rng=1 proof=1 derived=1\n'
KINDS=('battle','units','randomizer')
def need(ok,msg):
    if not ok:raise ValueError(msg)
def descriptor(raw):
    return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def expected_prefix(raw):
    rows=N.events(raw)
    indices=[i for i,line in enumerate(rows) if line.startswith('ACTION ')]
    need(len(indices)==72,'reference actions')
    need("stackNumber '1', actionType '8'" in rows[indices[8]] and 'target {35,19,}' in rows[indices[8]],'source melee')
    need("stackNumber '6', actionType '8'" in rows[indices[33]],'current action')
    return rows[:indices[33]]+rows[indices[8]:indices[9]]

def audit(session, expected_next):
    snapshots=session/'snapshots';p=snapshots/'34';live=session/'live'/'34';preview=session/'preview'
    need((live/'commit-receipt.txt').read_text()=='COMMITTED 34 TO 9\n','server commit receipt')
    for tag in ('rewound','returned','committed'):
        need((live/(tag+'.txt')).read_text()==RECEIPT,'server state receipt '+tag)
    need((p/'accepted.txt').read_text()=='1\n','native action acceptance')
    need((preview/'commit-request.txt').read_text()=='COMMIT 9 MELEE\n' and (preview/'rewound-render.txt').read_text()=='RENDERED 1\n','client receipt')
    need((preview/'rewound-active.txt').read_text()=='1\n' and (preview/'rewound-round.txt').read_text()=='1\n','client actor/round')
    need((preview/'rewound-state.txt').read_text()=='BATTLE UNITS BONUSES DERIVED MATCH\n','client state receipt')
    proof=unit_rows((snapshots/'9'/'units.txt').read_text().splitlines())
    need(len(proof)==14 and unit_rows((preview/'rewound-units.txt').read_text().splitlines())==proof,'client restored units')
    need(visual_rows((preview/'source-visual.txt').read_text(),proof)==visual_rows((preview/'rewound-visual.txt').read_text(),proof),'client sprite roundtrip')
    checks={}
    for kind in KINDS:
        for tag,i in [('rewound',9),('returned',34),('committed',9)]:
            data=(live/f'{tag}-{kind}.bin').read_bytes()
            need(data==(snapshots/str(i)/(kind+'.bin')).read_bytes(),'root '+tag+' '+kind)
            checks[tag+'-'+kind]=descriptor(data)
        post=(p/f'post-{kind}.bin').read_bytes()
        need(post==(snapshots/'9'/f'post-{kind}.bin').read_bytes(),'historical post '+kind)
        checks['post-'+kind]=descriptor(post)
        checks['next-'+kind]=descriptor((p/f'next-{kind}.bin').read_bytes())
    atomic(session/'comparison.json',encoded(dict(actual=checks,expected_next=expected_next)))
    for kind in KINDS:
        need(checks['next-'+kind]==expected_next[kind],'next state mismatch '+kind)
    lines=(p/'next.txt').read_text().splitlines()
    need(lines[0]=='1 8' and len(unit_rows(lines[1:]))==14,'next decision')
    return checks
def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('root','bin','archive'):p.add_argument('--'+key,type=Path,required=True)
    a=p.parse_args();root=a.root.resolve();binary=a.bin.resolve()/'vcmiclient';archive=a.archive.resolve()
    target=root/'castle-commit049';target.mkdir(exist_ok=True)
    session=Path(tempfile.mkdtemp(prefix='r26.1-',dir=target))
    for name in ('snapshots','live','preview','bridge','bin'):(session/name).mkdir()
    print('COMMIT049_SESSION',session,flush=True)
    report=dict(status='FAILED_OR_INTERRUPTED',training_labels=0,terminal=False,scope='cross_round_commit_known_action',full_state_verified=False,ui_rewind_verified=False,reference_sha256=REFERENCE_SHA)
    proc=None;old={};bp=session/'battle';bridge=session/'bridge'
    try:
        report['binary_sha256']=verify_build(binary.parent)
        plugin=binary.parent/'AI/libMMAI.so'
        need(plugin.is_file() and not plugin.is_symlink(),'private MMAI plugin')
        raw=plugin.read_bytes();sha=N.digest(raw)
        need((binary.parent/'MMAI.SHA256').read_text().split()==[sha,'AI/libMMAI.so'] and b'MMAI_HISTORY049_MATCH 5 16 round=1 actor=8' in raw,'MMAI identity')
        report['binary_sha256']['AI/libMMAI.so']=sha
        need(N.digest(archive.read_bytes())==ARCHIVE_SHA,'archive identity')
        data=N.read_archive(archive);plan=N.load(archive)
        prefix=expected_prefix(data['battle/actions.txt'])
        ai=[x for x in plan['steps'] if x['side']==1]
        prior=[x for x in ai if x['step']<34]
        reference_serial=next(i for i,x in enumerate(ai,1) if x['step']==10)
        reference_raw=data[f'bridge/request-{reference_serial}.json']
        need(N.digest(reference_raw)==ai[reference_serial-1]['ai_request_sha256'],'reference graph identity')
        reference=json.loads(reference_raw)
        atomic(session/'human-moves.txt',N.human_moves(plan))
        td=root/'trainer021';spec=importlib.util.spec_from_file_location('trainer021_original',td/'trainer.py')
        trainer=importlib.util.module_from_spec(spec);spec.loader.exec_module(trainer);trainer.sp=N.ProcessAPI()
        launch=session/'bin'
        for item in binary.parent.iterdir():(launch/item.name).symlink_to(item)
        settings={'VCMI_CASTLE_NATIVE':bridge,'VCMI_REPLAY042_HUMAN':session/'human-moves.txt',
                  'VCMI_CHECKPOINT049_DIR':session/'snapshots','VCMI_LIVE049_DIR':session/'live',
                  'VCMI_PREVIEW049_DIR':session/'preview','VCMI_CROSSCOMMIT049_DIR':session}
        for key,val in settings.items():
            old[key]=os.environ.get(key);os.environ[key]=str(val)
        proc=trainer.start('B13','MMAI',bp,cases=td/'cases',b=launch)
        serial=1;deadline=time.monotonic()+300;checks=None
        while time.monotonic()<deadline:
            if checks is None and (session/'snapshots'/'34'/'next.txt').exists():
                checks=audit(session,EXPECTED_NEXT)
                report.update(server_commit_verified=True,next_state_verified=True,checks=checks)
                print('CROSSCOMMIT049_NATIVE_STATE_MATCH',flush=True)
            need(proc.poll() is None,'client exited before next AI request')
            observed=N.events((bp/'actions.txt').read_bytes()) if (bp/'actions.txt').exists() else []
            N.check_prefix(prefix,observed)
            req=bridge/f'request-{serial}.json'
            if req.exists() and serial<=len(prior):
                step=prior[serial-1];raw=req.read_bytes();q=json.loads(raw)
                count=sum(x.startswith('ACTION ') for x in observed)
                if count<step['step']-1:
                    time.sleep(.025);continue
                need(count==step['step']-1,'prefix AI action sequence')
                need(N.digest(raw)==step['ai_request_sha256'] and q['serial']==serial and q['side']==1,'prefix graph identity')
                need(q['graph']['active_action_ids']==step['legal_ids'] and step['chosen'] in step['legal_ids'],'prefix legal action')
                need((bp/'castle-initial.txt').read_bytes()==data['battle/castle-initial.txt'],'initial proof')
                atomic(bridge/f'reply-{serial}.txt',(str(step['chosen'])+'\n').encode());serial+=1
                print('CROSSCOMMIT049_PREFIX',step['step'],flush=True)
                continue
            if serial==len(prior)+1 and req.exists() and (session/'snapshots'/'34'/'next.txt').exists():
                need(observed==prefix,'committed historical action and event log')
                raw=req.read_bytes();q=json.loads(raw)
                need(q['serial']==serial and q['side']==1,'next AI request identity')
                normalized=dict(q);normalized['serial']=reference_serial
                atomic(session/'graph-comparison.json',encoded(dict(actual_sha256=N.digest(raw),reference_sha256=N.digest(reference_raw),same_except_serial=normalized==reference,changed_keys=sorted(k for k in set(normalized)|set(reference) if normalized.get(k)!=reference.get(k)))))
                need(checks is not None,'missing native verification')
                need((session/'mma-history.txt').read_text()=='MMAI_HISTORY049_MATCH 5 16 round=1 actor=8\n','MMAI history receipt')
                need(normalized==reference,'next AI graph/request differs from historical root')
                report.update(status='CROSSCOMMIT049_PASS',original_actions=33,repeated_historical_actions=1,source=9,current=34,prefix_graph_matches=len(prior),next_request_matches_except_serial=True,mmai_history_verified=True,checks=checks,server_commit_verified=True,next_decision_verified=True)
                break
            time.sleep(.025)
        need(report['status']=='CROSSCOMMIT049_PASS','crosscommit timeout')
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
