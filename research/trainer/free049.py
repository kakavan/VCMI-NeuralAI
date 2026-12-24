#!/usr/bin/env python3
"""R20: one verified committed rewind, then human vs frozen G0031 B to terminal."""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import time
import sys
import hashlib
import subprocess
from checkpoint049 import verify_build, ARCHIVE_SHA, atomic, encoded
from continue049 import audit_step, audit_handoff, SECOND_REQUEST
from commit049 import audit as audit_commit, expected_prefix, DEFEND, REFERENCE_SHA
from import_human041 import parse_actions, ACTION, STACK, QTY, NAMES
import native_replay042 as N

MODEL_SHA='0c471bc85ff9c0cbac2c7ac62a34c478faf4d49885fe05aef1feb03d8f2db1bd'
NATIVE_COMMIT='23651d3305e2dbdedc510f73125ab3992d606c22'

def need(ok,msg):
    if not ok:raise ValueError(msg)

def logical_log(raw):
    # Raw trace retains cancelled actions. The branch starts at action 3,
    # whose pre-state is the verified original root. Replace the stale prompt.
    if raw and not raw.endswith(b'\n'):raw=raw[:raw.rfind(b'\n')+1]
    lines=raw.decode().splitlines()
    ix=[i for i,l in enumerate(lines) if l.startswith('ACTION ')]
    need(len(ix)>=3 and 'AUTO' not in lines,'missing committed opening or autofight')
    need(lines[ix[2]].split(' | ')[0]==DEFEND,'branch start')
    meta=lines[:ix[0]]
    need(meta.count('PROMPT 6')==1 and sum(l.startswith('PROMPT ') for l in meta)==1,'root prompt')
    return ('\n'.join(meta+lines[ix[2]:])+'\n').encode()

def check_ai(rows,records,complete=False):
    ai=[x for x in rows if x['side']==1]
    need(len(ai)<=len(records) and (not complete or len(ai)==len(records)),'AI journal coverage')
    for row,d in zip(ai,records):
        need(d['branch_step']==row['step'] and d['actor']==f"1:{row['actor']%7}" and d['type']==row['type'],'AI native actor/type mismatch')
    return len(ai)

def terminal(bp,values):
    rows=(bp/'castle-terminal.txt').read_text().splitlines()
    winner,kind=map(int,rows[0].split())
    need(winner in (0,1) and kind==0,'normal terminal battle only')
    need((bp/'B13.result').read_text().splitlines()[0]==rows[0],'terminal result header')
    seen=set();counts=[[0]*7 for _ in range(2)]
    for line in rows[1:]:
        m=STACK.fullmatch(line);need(m is not None,'terminal stack record')
        uid,side,name,count,hexid=m.groups();uid=int(uid);side=int(side);count=int(count)
        need(0<=uid<14 and uid not in seen and side==uid//7 and name==NAMES[uid%7] and 0<=count<=QTY[uid%7],'terminal stack identity')
        seen.add(uid);counts[side][uid%7]=count
    need(seen==set(range(14)) and not any(counts[1-winner]) and any(counts[winner]),'terminal count coverage')
    start=sum(q*v for q,v in zip(QTY,values));remaining=[sum(q*v for q,v in zip(c,values)) for c in counts]
    return dict(winner=winner,final_counts=counts,initial_value=start,remaining_value=remaining,loss_pct=[100*(start-x)/start for x in remaining])

def read_log(bp):
    p=bp/'actions.txt'
    return p.read_bytes() if p.exists() else b''

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('root','bin','archive'):p.add_argument('--'+key,type=Path,required=True)
    a=p.parse_args();root=a.root.resolve();binary=a.bin.resolve()/'vcmiclient';archive=a.archive.resolve()
    target=root/'castle-commit049';target.mkdir(exist_ok=True)
    session=Path(tempfile.mkdtemp(prefix='r20-',dir=target))
    for name in ('snapshots','live','preview','bridge','bin'):(session/name).mkdir()
    print('COMMIT049_SESSION',session,flush=True)
    report=dict(status='FAILED_OR_INTERRUPTED',training_labels=0,terminal=False,scope='fixed_initial_rewind_then_free_play',full_state_verified=False,ui_rewind_verified=False,reference_sha256=REFERENCE_SHA)
    proc=None;old={};bp=session/'battle';bridge=session/'bridge';records=[]
    try:
        report['binary_sha256']=verify_build(binary.parent)
        need(N.digest(archive.read_bytes())==ARCHIVE_SHA,'archive identity')
        data=N.read_archive(archive);plan=N.load(archive)
        prefix=expected_prefix(data['battle/actions.txt']);ai=[x for x in plan['steps'] if x['side']==1]
        need(ai[0]['step']==2 and ai[0]['chosen']==973,'first opponent step')
        native=root/'programs/vcmi-native039-docs'
        # Read existing native code, never checkout/modify the old working directory.
        actual=subprocess.check_output(['git','-C',str(native),'rev-parse','HEAD'],text=True).strip()
        need(actual==NATIVE_COMMIT,'native039 docs revision differs; preserve it and diagnose')
        need(not subprocess.check_output(['git','-C',str(native),'status','--porcelain','--untracked-files=no'],text=True).strip(),'native039 tracked source changed')
        sys.path.insert(0,str(native/'research/039-native'))
        import play_native039 as P
        weight=root/'models/CASTLE/G0031-B/weights.json'
        need(P.digest(weight)==MODEL_SHA,'frozen G0031 B hash')
        model=P.load(weight);need(model['MOVE'][0].shape[0]==901,'feature width')
        report.update(model_sha256=MODEL_SHA,native_docs_commit=actual)
        atomic(session/'human-moves.txt',N.human_moves(plan))
        td=root/'trainer021';spec=importlib.util.spec_from_file_location('trainer021_original',td/'trainer.py')
        trainer=importlib.util.module_from_spec(spec);spec.loader.exec_module(trainer);trainer.sp=N.ProcessAPI()
        launch=session/'bin'
        for item in binary.parent.iterdir():(launch/item.name).symlink_to(item)
        settings={'VCMI_CASTLE_NATIVE':bridge,'VCMI_REPLAY042_HUMAN':session/'human-moves.txt',
                  'VCMI_CHECKPOINT049_DIR':session/'snapshots','VCMI_LIVE049_DIR':session/'live',
                  'VCMI_PREVIEW049_DIR':session/'preview','VCMI_COMMIT049_DIR':session,
                  'VCMI_CONTINUE049_DIR':session,'VCMI_FREE049_DIR':session}
        for key,val in settings.items():
            old[key]=os.environ.get(key);os.environ[key]=str(val)
        proc=trainer.start('B13','MMAI',bp,cases=td/'cases',b=launch)
        replied=False;continued=False;announced=False;serial=3
        start=last=time.monotonic();previous=b''
        values=json.loads(data['bridge/request-1.json'])['creature_values']
        while True:
            now=time.monotonic()
            need(now-start<3600 and now-last<300,'free-play timeout (one hour total, five minutes inactive)')
            raw=read_log(bp)
            if raw!=previous:last=now;previous=raw
            observed=N.events(raw)
            N.check_prefix(prefix,observed[:len(prefix)])
            if not continued:need(len(observed)<=len(prefix),'unexpected opening events')
            if proc.poll() is not None:break
            req=bridge/'request-1.json'
            if not replied and req.exists():
                payload=req.read_bytes()
                if len([x for x in observed if x.startswith('ACTION ')])<1:
                    time.sleep(.025);continue
                q=json.loads(payload);step=ai[0]
                need(N.digest(payload)==step['ai_request_sha256'] and q['serial']==1 and q['side']==1,'first graph identity')
                need(q['graph']['active_action_ids']==step['legal_ids'] and step['chosen'] in step['legal_ids'],'first action legality')
                need((bp/'castle-initial.txt').read_bytes()==data['battle/castle-initial.txt'],'initial proof')
                atomic(bridge/'reply-1.txt',b'973\n');replied=True
            if not continued and (bridge/'request-2.json').exists() and (session/'snapshots'/'3'/'next.txt').exists():
                need(replied and observed==prefix,'committed action log')
                payload=(bridge/'request-2.json').read_bytes();q=json.loads(payload)
                ids=q['graph']['active_action_ids']
                need(N.digest(payload)==SECOND_REQUEST and q['serial']==2 and q['side']==1 and 973 in ids and q['action_types']['973']==3,'verified enemy action')
                report['commit_checks']=audit_commit(session)
                records.append(dict(serial=2,branch_step=2,actor='1:6',type=3,chosen=973,request_sha256=N.digest(payload),policy='fixed_verified_response'))
                atomic(bridge/'reply-2.txt',b'973\n');continued=True
            if continued and not announced and (session/'human-handoff.txt').exists() and (session/'snapshots'/'4'/'next.txt').exists():
                if len((session/'human-handoff.txt').read_text().splitlines())!=15 or len((session/'snapshots'/'4'/'next.txt').read_text().splitlines())!=15:
                    time.sleep(.025);continue
                report['enemy_action']=audit_step(session,4)
                report['handoff']=audit_handoff(session)
                print('FREE049_HUMAN_READY: play normally against G0031 B. No further rewind, no autofight, no retreat.',flush=True)
                announced=True;last=now
            req=bridge/f'request-{serial}.json'
            if announced and req.exists():
                logical=logical_log(raw)
                rows=parse_actions(logical)
                if check_ai(rows,records)<len(records):
                    time.sleep(.025);continue
                payload=req.read_bytes();q=json.loads(payload)
                need(q['serial']==serial and q['side']==1 and q['creature_values']==values,'new request identity')
                ids=q['graph']['active_action_ids'];need(ids and len(ids)==len(set(ids)) and set(q['action_types'])=={str(i) for i in ids},'legal coverage')
                text=(bridge/f'render-{serial}.txt').read_text()
                chosen,evidence=P.select(q,text,logical.decode(),model)
                need(chosen in ids and evidence['history']==len(rows),'model branch history or legality')
                records.append(dict(serial=serial,branch_step=len(rows)+1,actor=evidence['actor'],type=evidence['action']['type'],chosen=chosen,request_sha256=N.digest(payload),policy='G0031-B',evidence=evidence))
                atomic(session/'branch-decisions.jsonl',b''.join(encoded(x)+b'\n' for x in records))
                atomic(bridge/f'reply-{serial}.txt',(str(chosen)+'\n').encode());serial+=1;last=now
                print('FREE049_AI',serial-1,'branch action',len(rows)+1,chosen,flush=True)
            time.sleep(.025)
        need(proc.returncode==0 and announced,'incomplete game')
        raw=read_log(bp);logical=logical_log(raw);rows=parse_actions(logical)
        check_ai(rows,records,True)
        need(any(x['side']==0 for x in rows[2:]) and len(records)>1,'no independent continuation')
        need('CASTLE_NATIVE_FAILED' not in (bp/'console.log').read_text(errors='replace'),'native failure')
        # All accepted native boundaries retained locally; no cancelled prefix in logical branch.
        actions=[x for x in N.events(raw) if x.startswith('ACTION ')]
        need(len(actions)==len(rows)+2,'cancelled prefix length')
        for i in range(1,len(actions)+1):
            need((session/'snapshots'/str(i)/'accepted.txt').read_text()=='1\n','native action acceptance '+str(i))
        need(P.digest(weight)==MODEL_SHA,'model changed')
        outcome=terminal(bp,values)
        atomic(session/'branch-actions.txt',logical)
        atomic(session/'branch-decisions.jsonl',b''.join(encoded(x)+b'\n' for x in records))
        report.update(status='FREE049_PASS',terminal=True,outcome=outcome,branch_actions=len(rows),
                      cancelled_actions=2,manual_human_actions=sum(x['side']==0 for x in rows)-1,
                      model_decisions=len(records)-1,scripted_enemy_decisions=1,
                      branch_sha256=N.digest(logical),raw_action_sha256=N.digest(raw),decisions_sha256=N.digest((session/'branch-decisions.jsonl').read_bytes()))
    except Exception as e:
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
