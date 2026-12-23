#!/usr/bin/env python3
"""Two-action branch pilot on the winning B13 recording. No terminal labels."""
import argparse
import fcntl
import importlib.util
import json
import os
from pathlib import Path
import time
from replay042 import load
from import_human041 import read_archive, digest, encoded, atomic, need, parse_actions
from native_replay042 import events, human_moves, check_prefix, stop_group, ProcessAPI

BINARY_SHA='48848a7032c670e4545414a837c8cf6ce08ea7e249e0c03a62d37cf39bbddf5a'
ARCHIVE_SHA='7290f33d5e1a8236113db802558edc57deb91d5f93fcf1b25b4eaff6640f590a'


def setup(archive):
    need(digest(archive.read_bytes())==ARCHIVE_SHA,'winning archive identity')
    plan=load(archive);files=read_archive(archive);steps=plan['steps']
    need([s['side'] for s in steps[:4]]==[0,1,0,1] and [steps[i]['native_type'] for i in (0,2)]==[6,6],'pilot opening')
    raw=files['bridge/request-1.json'];q=json.loads(raw)
    choices={'control':steps[1]['chosen']}
    for name,kind in [('wait',0),('defend',1)]:
        ids=[int(k) for k,v in q['action_types'].items() if v==kind]
        need(len(ids)==1 and ids[0] in q['graph']['active_action_ids'],'unique legal alternative')
        choices[name]=ids[0]
    need(len(set(choices.values()))==3,'distinct alternatives')
    obs=events(files['battle/actions.txt']);bound=[i for i,v in enumerate(obs) if v.startswith('ACTION ')]
    return plan,files,choices,obs[:bound[1]],obs[:bound[3]]


def transition(raw,plan,mode):
    rows=parse_actions(raw)
    need(len(rows)==3,'expected exactly three accepted actions')
    for i in (0,2):
        expected=plan['steps'][i];r=rows[i]
        need(all(r[k]==expected[k] for k in ('side','actor','native_type','targets')),'human continuation differs')
    r=rows[1];ref=plan['steps'][1]
    need(r['side']==1 and r['actor']==ref['actor'] and r['stacks']==ref['stacks'],'branch action origin differs')
    kind={'control':ref['native_type'],'wait':6,'defend':7}[mode]
    targets=ref['targets'] if mode=='control' else []
    need(r['native_type']==kind and r['targets']==targets,'branch action differs')
    return rows


def attempt(trainer,root,binary,plan,files,choices,prefix,control_prefix,mode,rep):
    run=root/'castle-branch042'/trainer.stamp();run.mkdir(parents=True,mode=0o700)
    bridge=run/'bridge';bridge.mkdir();bp=run/'battle';launch=run/'bin';launch.mkdir()
    for item in binary.parent.iterdir():
        if item.name!='vcmiclient':(launch/item.name).symlink_to(item)
    (launch/'vcmiclient').symlink_to(binary)
    # Only the two human decisions in the verified opening are supplied.
    atomic(run/'human-moves.txt',human_moves(dict(steps=plan['steps'][:3])))
    report=dict(mode=mode,repeat=rep,run=str(run),root_step=2,chosen=choices[mode],status='STARTING',training_labels=0,terminal=False)
    proc=None;sent=False;start=time.monotonic()
    old={k:os.environ.get(k) for k in ('VCMI_CASTLE_NATIVE','VCMI_REPLAY042_HUMAN')}
    try:
        os.environ['VCMI_CASTLE_NATIVE']=str(bridge);os.environ['VCMI_REPLAY042_HUMAN']=str(run/'human-moves.txt')
        proc=trainer.start('B13','MMAI',bp,cases=root/'trainer021/cases',b=launch)
        while True:
            need(time.monotonic()-start<180,'branch timeout')
            raw=(bp/'actions.txt').read_bytes() if (bp/'actions.txt').is_file() else b''
            obs=events(raw)
            if not sent:
                check_prefix(prefix,obs)
                first=bridge/'request-1.json'
                if first.is_file() and obs==prefix:
                    need(first.read_bytes()==files['bridge/request-1.json'],'root request mismatch')
                    need((bp/'castle-initial.txt').read_bytes()==files['battle/castle-initial.txt'],'initial proof mismatch')
                    atomic(bridge/'reply-1.txt',(str(choices[mode])+'\n').encode());sent=True
                    print('BRANCH042_ROOT_MATCH',mode,rep,choices[mode],flush=True)
            else:
                need(obs[:len(prefix)]==prefix,'verified prefix changed')
                need(sum(v.startswith('ACTION ') for v in obs)<=3,'unexpected extra action')
                second=bridge/'request-2.json'
                if second.is_file() and sum(v.startswith('ACTION ') for v in obs)==3 and raw.endswith(b'\n'):
                    rows=transition(raw,plan,mode)
                    q=json.loads(second.read_bytes())
                    need(q['serial']==2 and q['side']==1 and len(q['values'])==2 and all(type(v) is int and 0<=v<=1000 for v in q['values']),'next observation')
                    need(q['start_total']==json.loads(files['bridge/request-1.json'])['start_total'],'value scale')
                    if mode=='control':
                        need(obs==control_prefix and second.read_bytes()==files['bridge/request-2.json'],'control successor mismatch')
                    report.update(status='PREFIX_BRANCH_OBSERVED',root_request_sha256=digest(files['bridge/request-1.json']),next_request_sha256=digest(second.read_bytes()),events_sha256=digest(encoded(obs)),next_values=q['values'],accepted_actions=len(rows))
                    # Intentionally do not send a second reply; no terminal result claimed.
                    break
            need(proc.poll() is None,'client exited before successor observation')
            time.sleep(.025)
    except (OSError,ValueError,RuntimeError,KeyError,IndexError) as e:
        report.update(status='FAILED',error=str(e));print('BRANCH042_FAILED',str(e),flush=True)
    finally:
        if proc is not None:stop_group(proc)
        for k,v in old.items():
            if v is None:os.environ.pop(k,None)
            else:os.environ[k]=v
        atomic(run/'report.json',encoded(report));print('BRANCH042_RESULT',json.dumps(report),flush=True)
    return report


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',type=Path,required=True);p.add_argument('--binary',type=Path,required=True);p.add_argument('--archive',type=Path,required=True);a=p.parse_args()
    root=a.root.resolve();binary=a.binary.resolve();archive=a.archive.resolve()
    need(digest(binary.read_bytes())==BINARY_SHA,'replay binary differs')
    plan,files,choices,prefix,control=setup(archive)
    td=root/'trainer021';spec=importlib.util.spec_from_file_location('trainer021_original',td/'trainer.py')
    trainer=importlib.util.module_from_spec(spec);spec.loader.exec_module(trainer);trainer.sp=ProcessAPI()
    base=root/'castle-branch042';base.mkdir(exist_ok=True)
    with (base/'campaign.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        reports=[];summary=base/f'campaign-{trainer.stamp()}.json'
        try:
            for mode in ('control','wait','defend'):
                for rep in (1,2):
                    r=attempt(trainer,root,binary,plan,files,choices,prefix,control,mode,rep);reports.append(r)
                    need(r['status']=='PREFIX_BRANCH_OBSERVED','branch did not reach successor')
                need(all(reports[-1][k]==reports[-2][k] for k in ('root_request_sha256','next_request_sha256','events_sha256','next_values')),'branch repeat mismatch')
            status='BRANCH_PILOT_PASS'
        except BaseException:
            status='FAILED_OR_INTERRUPTED';raise
        finally:
            atomic(summary,encoded(dict(status=status,reports=reports,training_labels=0,full_state_verified=False)))
            print('BRANCH042_SUMMARY',summary,status,flush=True)
    return 0

if __name__=='__main__':raise SystemExit(main())
