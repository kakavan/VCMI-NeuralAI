#!/usr/bin/env python3
"""R30 real human play against frozen G0031 B, no replay file, one game process."""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import time
import sys
import subprocess
from checkpoint049 import verify_build, ARCHIVE_SHA, atomic, encoded
from free049 import terminal, check_ai, MODEL_SHA, NATIVE_COMMIT
from import_human041 import parse_actions
from interactive049_journal import branch
import native_replay042 as N

def need(ok,msg):
    if not ok:raise ValueError(msg)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('root','bin','archive'):p.add_argument('--'+key,type=Path,required=True)
    a=p.parse_args();root=a.root.resolve();binary=a.bin.resolve()/'vcmiclient'
    target=root/'castle-commit049';target.mkdir(exist_ok=True)
    session=Path(tempfile.mkdtemp(prefix='r30.2-',dir=target))
    for name in ('snapshots','preview','bridge','bin'):(session/name).mkdir()
    print('COMMIT049_SESSION',session,flush=True)
    report=dict(status='FAILED_OR_INTERRUPTED',training_labels=0,terminal=False,scope='human_event_driven_rewind_prototype')
    proc=None;old={};bp=session/'battle';bridge=session/'bridge';records=[]
    try:
        report['binary_sha256']=verify_build(binary.parent)
        need(N.digest(a.archive.read_bytes())==ARCHIVE_SHA,'reference initial battle identity')
        data=N.read_archive(a.archive);values=json.loads(data['bridge/request-1.json'])['creature_values']
        native=root/'programs/vcmi-native039-docs'
        need(subprocess.check_output(['git','-C',str(native),'rev-parse','HEAD'],text=True).strip()==NATIVE_COMMIT,'native039 revision')
        need(not subprocess.check_output(['git','-C',str(native),'status','--porcelain','--untracked-files=no'],text=True).strip(),'native source modified')
        sys.path.insert(0,str(native/'research/039-native'))
        import play_native039 as P
        weight=root/'models/CASTLE/G0031-B/weights.json'
        need(P.digest(weight)==MODEL_SHA,'frozen model hash')
        model=P.load(weight);need(model['MOVE'][0].shape[0]==901,'feature width')
        td=root/'trainer021';spec=importlib.util.spec_from_file_location('trainer021_original',td/'trainer.py')
        trainer=importlib.util.module_from_spec(spec);spec.loader.exec_module(trainer);trainer.sp=N.ProcessAPI()
        launch=session/'bin'
        for item in binary.parent.iterdir():(launch/item.name).symlink_to(item)
        settings={'VCMI_CASTLE_NATIVE':bridge,'VCMI_CHECKPOINT049_DIR':session/'snapshots',
                  'VCMI_PREVIEW049_DIR':session/'preview','VCMI_INTERACTIVE049_DIR':session/'preview'}
        for key in ('VCMI_REPLAY042_HUMAN','VCMI_LIVE049_DIR','VCMI_CROSSCOMMIT049_DIR','VCMI_FREE049_DIR','VCMI_COMMIT049_DIR','VCMI_SCRUB049_MANUAL'):
            need(not os.environ.get(key),'conflicting experimental environment '+key)
        for key,val in settings.items():
            old[key]=os.environ.get(key);os.environ[key]=str(val)
        proc=trainer.start('B13','MMAI',bp,cases=td/'cases',b=launch)
        report.update(client_pid=proc.pid,model_sha256=MODEL_SHA)
        print('R30.2 HUMAN GAME: normal controls immediately; wheel browses previous own turns; click a legal action to commit. No Enter, scripted actions, spells, retreat or autofight.',flush=True)
        serial=1;start=time.monotonic()
        while proc.poll() is None:
            need(time.monotonic()-start<4*3600,'four hour game limit')
            req=bridge/f'request-{serial}.json'
            if not req.exists():time.sleep(.03);continue
            raw=(bp/'actions.txt').read_bytes()
            logical,indices,plays,pending=branch(raw)
            need(pending is None,'unconfirmed human root before AI request')
            rows=parse_actions(logical)
            selected_records=[records[i-1] for i in indices]
            check_ai(rows,selected_records,True)
            qraw=req.read_bytes();q=json.loads(qraw)
            need(q['serial']==serial and q['side']==1 and q['creature_values']==values,'request identity')
            need((bp/'castle-initial.txt').read_bytes()==data['battle/castle-initial.txt'],'initial proof')
            ids=q['graph']['active_action_ids']
            need(ids and len(ids)==len(set(ids)) and set(q['action_types'])=={str(i) for i in ids},'legal coverage')
            chosen,evidence=P.select(q,(bridge/f'render-{serial}.txt').read_text(),logical.decode(),model)
            need(chosen in ids and evidence['history']==len(rows),'model history or legality')
            records.append(dict(serial=serial,branch_step=len(rows)+1,actor=evidence['actor'],type=evidence['action']['type'],chosen=chosen,request_sha256=N.digest(qraw),policy='G0031-B',evidence=evidence))
            atomic(session/'all-decisions.jsonl',b''.join(encoded(x)+b'\n' for x in records))
            atomic(bridge/f'reply-{serial}.txt',(str(chosen)+'\n').encode());serial+=1
            print('R30_AI',serial-1,'branch action',len(rows)+1,chosen,flush=True)
        need(proc.returncode==0,'native process exited nonzero')
        raw=(bp/'actions.txt').read_bytes()
        logical,indices,plays,pending=branch(raw)
        need(pending is None,'unfinished human root')
        rows=parse_actions(logical);selected_records=[records[i-1] for i in indices];check_ai(rows,selected_records,True)
        need('CASTLE_NATIVE_FAILED' not in (bp/'console.log').read_text(errors='replace'),'native AI failure')
        receipts=[]
        snapshots=session/'snapshots'
        raw_actions=sum(x.startswith(b'ACTION ') for x in raw.splitlines())
        for i in range(1,raw_actions+1):
            s=snapshots/str(i)
            need((s/'accepted.txt').read_text()=='1\n','native action acceptance')
            if (s/'interactive.txt').is_file():receipts.append(tuple(map(int,(s/'interactive.txt').read_text().split()[:3])))
        need(receipts==plays,'server and human branch receipts')
        rewinds=[x for x in plays if x[0]!=x[1]]
        mma=(session/'preview'/'mma-roots.txt').read_text().splitlines()
        need([int(x.split()[1]) for x in mma if x.startswith('RESTORE ')]==[x[1] for x in rewinds],'AI history restore coverage')
        need(P.digest(weight)==MODEL_SHA,'model changed')
        outcome=terminal(bp,values)
        atomic(session/'branch-actions.txt',logical)
        atomic(session/'branch-decisions.jsonl',b''.join(encoded(x)+b'\n' for x in selected_records))
        report.update(status='INTERACTIVE049_COMPLETE',terminal=True,outcome=outcome,rewinds=len(rewinds),manual_human_actions=sum(x['side']==0 for x in rows),model_decisions=len(selected_records),raw_actions=raw_actions,branch_actions=len(rows),branch_sha256=N.digest(logical),raw_action_sha256=N.digest(raw),repeated_rewind_acceptance=len(rewinds)>=2)
    except BaseException as e:
        report['error']=repr(e);raise
    finally:
        if proc is not None:N.stop_group(proc)
        for key,val in old.items():
            if val is None:os.environ.pop(key,None)
            else:os.environ[key]=val
        report['recorded_ai_replies']=len(records)
        atomic(session/'report.json',encoded(report))
        print('COMMIT049_SUMMARY',session/'report.json',report['status'],flush=True)
    return 0
if __name__=='__main__':raise SystemExit(main())
