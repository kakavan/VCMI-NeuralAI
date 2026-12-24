#!/usr/bin/env python3
"""R28: repeat full historical suffix after cross-round rewind, audit terminal outcome."""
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
from crosscommit049_r1 import audit, EXPECTED_NEXT, expected_prefix, REFERENCE_SHA

def need(ok,msg):
    if not ok:raise ValueError(msg)

def continuation(plan,raw):
    rows=N.events(raw)
    indices=[i for i,line in enumerate(rows) if line.startswith('ACTION ')]
    need(len(indices)==72,'reference actions')
    prefix=expected_prefix(raw)
    # First 33 executed actions, then historical actions 9..72. The original
    # prompt 19 is intercepted by the already compiled R26.3 commit hook.
    expected=rows[:indices[33]]+rows[indices[8]:]
    need(expected[:len(prefix)]==prefix,'commit prefix identity')
    need(sum(l.startswith('ACTION ') for l in expected)==97,'continuation length')
    ai=[x for x in plan['steps'] if x['side']==1]
    prior=[(i,x,x['step']-1) for i,x in enumerate(ai,1) if x['step']<34]
    after=[(i,x,33+x['step']-9) for i,x in enumerate(ai,1) if 10<=x['step']<=72]
    need(len(prior)==15 and len(after)==26 and after[0][1]['step']==10 and after[-1][0]==30,'AI coverage')
    human=N.human_moves(plan).splitlines()
    need(len(human)==42 and human[4]==b'1 8 2 35 19' and len([x for x in plan['steps'] if x['side']==0 and x['step']<34])==18,'human script identity')
    moves=b'\n'.join(human[:18]+human[5:])+b'\n'
    return expected,prior,after,moves

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('root','bin','archive'):p.add_argument('--'+key,type=Path,required=True)
    a=p.parse_args();root=a.root.resolve();binary=a.bin.resolve()/'vcmiclient';archive=a.archive.resolve()
    target=root/'castle-commit049';target.mkdir(exist_ok=True)
    session=Path(tempfile.mkdtemp(prefix='r28-',dir=target))
    for name in ('snapshots','live','preview','bridge','bin'):(session/name).mkdir()
    print('COMMIT049_SESSION',session,flush=True)
    report=dict(status='FAILED_OR_INTERRUPTED',training_labels=0,terminal=False,scope='cross_round_terminal_historical_continuation',full_state_verified=False,ui_rewind_verified=False,reference_sha256=REFERENCE_SHA)
    proc=None;old={};bp=session/'battle';bridge=session/'bridge'
    try:
        report['binary_sha256']=verify_build(binary.parent)
        facade=binary.parent/'libvcmi.so'
        need(b'MMAI_HISTORY049_MATCH 5 16 round=1 actor=8' in facade.read_bytes(),'MMAI history hook absent in verified facade')
        report['mmai_facade_sha256']=report['binary_sha256']['libvcmi.so']
        need(N.digest(archive.read_bytes())==ARCHIVE_SHA,'archive identity')
        data=N.read_archive(archive);plan=N.load(archive)
        need(report['binary_sha256']=={'vcmiclient':'3f5df9b3103e2aec2894a3f9ae6bf25a219ea835cfc3e3005a9be9fd66a99711','vcmiserver':'68b0eda8c382e0234f91cb36c57f86b9226a3535e49ba1a48d36658518d40aa3','libvcmi.so':'e6ccaf28ca6c3d853fe5ed6e012037993e4e06bec81ce05b187e83ff9d978998'},'R26.3 binary identity')
        prefix,prior,after,moves=continuation(plan,data['battle/actions.txt'])
        schedule=prior+after
        atomic(session/'human-moves.txt',moves)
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
        serial=1;deadline=time.monotonic()+300;checks=None;matches=[]
        while time.monotonic()<deadline:
            observed=N.events((bp/'actions.txt').read_bytes()) if (bp/'actions.txt').exists() else []
            N.check_prefix(prefix,observed)
            if proc.poll() is not None:
                need(proc.returncode==0,'native client nonzero exit')
                need(serial==len(schedule)+1 and len(matches)==41 and checks is not None,'terminal AI coverage')
                need(observed==prefix,'terminal event sequence')
                need({x.name for x in (session/'snapshots').iterdir()}=={str(k) for k in range(1,98)},'terminal snapshot coverage')
                for k in range(1,98):
                    need((session/'snapshots'/str(k)/'accepted.txt').read_text()=='1\n','native acceptance '+str(k))
                actual_result=(bp/'B13.result').read_bytes()
                expected_result=data['battle/B13.result']
                atomic(session/'terminal-comparison.json',encoded(dict(actual_sha256=N.digest(actual_result),reference_sha256=N.digest(expected_result),equal=actual_result==expected_result)))
                need(actual_result==expected_result and actual_result,'terminal result mismatch')
                need('CASTLE_NATIVE_FAILED' not in (bp/'console.log').read_text(errors='replace'),'native failure marker')
                report.update(status='TERMINALREWIND049_PASS',original_actions=33,repeated_historical_actions=64,source=9,current=34,prefix_graph_matches=len(prior),continuation_graph_matches=len(after),native_actions=97,next_request_matches_except_serial=True,next_decision_verified=True,terminal=True,terminal_result_sha256=N.digest(actual_result),terminal_result_match=True)
                break
            req=bridge/f'request-{serial}.json'
            if not req.exists():
                time.sleep(.025);continue
            need(serial<=len(schedule),'unexpected request')
            ref_serial,step,count=schedule[serial-1]
            count_now=sum(x.startswith('ACTION ') for x in observed)
            if count_now<count:
                time.sleep(.025);continue
            need(count_now==count,'AI action sequence')
            raw=req.read_bytes();q=json.loads(raw)
            reference_raw=data[f'bridge/request-{ref_serial}.json']
            need(N.digest(reference_raw)==step['ai_request_sha256'],'archived request identity')
            reference=json.loads(reference_raw)
            need(q['serial']==serial and q['side']==1,'request identity')
            normalized=dict(q);normalized['serial']=ref_serial
            item=dict(serial=serial,reference_serial=ref_serial,reference_step=step['step'],native_actions=count_now,actual_sha256=N.digest(raw),reference_sha256=N.digest(reference_raw),changed_keys=sorted(k for k in set(normalized)|set(reference) if normalized.get(k)!=reference.get(k)))
            matches.append(item)
            atomic(session/'graph-comparison.json',encoded(matches))
            need(normalized==reference,'historical graph mismatch at '+str(step['step']))
            need(q['graph']['active_action_ids']==step['legal_ids'] and step['chosen'] in step['legal_ids'],'legal action mismatch')
            need((bp/'castle-initial.txt').read_bytes()==data['battle/castle-initial.txt'],'initial proof')
            if serial<=len(prior):
                need(raw==reference_raw,'prefix request bytes')
            if serial==len(prior)+1:
                checks=audit(session,EXPECTED_NEXT)
                need((session/'mma-history.txt').read_text()=='MMAI_HISTORY049_MATCH 5 16 round=1 actor=8\n','MMAI history receipt')
                report.update(server_commit_verified=True,next_state_verified=True,mmai_history_verified=True,checks=checks)
            print('TERMINALREWIND049_GRAPH_MATCH',serial,ref_serial,step['step'],flush=True)
            atomic(bridge/f'reply-{serial}.txt',(str(step['chosen'])+'\n').encode())
            serial+=1
        need(report['status']=='TERMINALREWIND049_PASS','terminal continuation timeout')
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
