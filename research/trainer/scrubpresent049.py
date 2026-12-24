#!/usr/bin/env python3
"""R29: verify all retained human roots and every navigated client state."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import tempfile
import live049
from client049 import unit_rows
from checkpoint049 import atomic, encoded
from viewround049 import visual_rows
from scrub049_patch import LIMIT, ROUTE
from frame049 import audit as audit_pngs

def need(ok,msg):
    if not ok:raise ValueError(msg)

def audit(folder,snapshots,human_steps,manual=False):
    need(len(human_steps)==LIMIT and human_steps[4]==9 and human_steps[-1]==34,'human root coverage')
    need((folder/'receipt.txt').read_text()=='SCRUB049_MATCH 19\n','completion receipt')
    def group(label,step):
        proof=unit_rows((folder/(label+'-units.txt')).read_text().splitlines())
        expected=unit_rows((snapshots/str(step)/'units.txt').read_text().splitlines())
        need(proof==expected and len(proof)==14,'unit proof '+label)
        rnd,actor=map(int,(snapshots/str(step)/'before.txt').read_text().splitlines()[0].split())
        need((folder/(label+'-round.txt')).read_text()==f'{rnd}\n','round '+label)
        need((folder/(label+'-active.txt')).read_text()==f'{actor}\n','actor '+label)
        need((folder/(label+'-state.txt')).read_text()=='BATTLE UNITS BONUSES DERIVED MATCH\n','state '+label)
        return dict(step=step,round=rnd,actor=actor,units=proof,visual=visual_rows((folder/(label+'-visual.txt')).read_text(),proof))
    history=[group(f'history-{i}',step) for i,step in enumerate(human_steps,1)]
    rows=[tuple(map(int,line.split())) for line in (folder/'visits.txt').read_text().splitlines()]
    need(2<=len(rows)<=64,'visit count')
    need((folder/'done').read_text()==f'{len(rows)}\n','final render')
    cursor=LIMIT;visited=[]
    for serial,(i,old,new) in enumerate(rows,1):
        need(i==serial and old==cursor and 1<=new<=LIMIT,'cursor sequence')
        if manual:
            direction=int((folder/f'wheel-{i}.txt').read_text())
            need(direction in (-1,1) and new==max(1,min(LIMIT,old+direction)),'wheel sequence')
        else:
            need(i<=len(ROUTE) and new==ROUTE[i-1],'automatic route')
        label=f'visit-{i}'
        need(group(label,human_steps[new-1])==history[new-1],'historical visual mismatch')
        need((folder/(label+'-render.txt')).read_text()==f'RENDERED {i}\n','render receipt')
        visited.append(dict(serial=i,old=old,new=new,step=human_steps[new-1],round=history[new-1]['round']))
        cursor=new
    need(cursor==LIMIT and any(x['new']<x['old'] for x in visited) and any(x['new']>x['old'] for x in visited),'return and both directions')
    if not manual:need(len(rows)==len(ROUTE),'automatic coverage')
    return history,visited


def audit_frames(folder,visited):
    frames=audit_pngs(folder,visited)
    need(len(frames)==len(visited),'presented frame coverage')
    need((folder/'drawn').read_text()==(folder/'done').read_text()==f'{len(frames)}\n','draw and present receipt')
    oldest=min(frames,key=lambda x:x['new'])
    latest=frames[-1]
    need(oldest['new']<latest['new']==LIMIT,'sample roots')
    need(oldest['dimensions']==latest['dimensions'],'sample dimensions')
    need(oldest['sha256']!=latest['sha256'],'historical and current screenshots identical')
    return frames,[oldest['file'],latest['file']]

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('root','bin','archive'):p.add_argument('--'+key,type=Path,required=True)
    a=p.parse_args();root=a.root.resolve()
    target=root/'castle-preview049';target.mkdir(exist_ok=True)
    session=Path(tempfile.mkdtemp(prefix='r29.1-',dir=target))
    prior=root/'castle-live049';before=set(prior.iterdir()) if prior.exists() else set()
    old=os.environ.get('VCMI_PREVIEW049_DIR')
    manual='VCMI_SCRUB049_MANUAL' in os.environ
    report=dict(status='FAILED_OR_INTERRUPTED',training_labels=0,live_restore_verified=False,ui_rewind_verified=False,scope='indexed_client_preview_only',manual=manual)
    print('PREVIEW049_SESSION',session,flush=True)
    try:
        os.environ['VCMI_PREVIEW049_DIR']=str(session)
        if manual:print('SCRUB049: wait for pause at human decision 19, scroll DOWN slowly for earlier positions, UP for later. Each rendered position is held for 1.2 seconds. Return to 19 to resume. No clicks. 120 seconds total.',flush=True)
        need(live049.main()==0,'R15 controls failed')
        created=set(prior.iterdir())-before
        need(len(created)==1,'ambiguous live session')
        raw=(created.pop()/'report.json').read_bytes();control=json.loads(raw)
        need(control['status']=='LIVE049_PASS' and control['comparisons']==12,'R15 control receipt')
        control_path=Path(control['control_session'])
        baseline=json.loads((control_path/'report.json').read_bytes())
        need(baseline['status']=='CHAIN049_PASS' and baseline['snapshots']==72,'original replay')
        steps=[r['step'] for r in baseline['rows'] if "side '0'" in r['action']][:LIMIT]
        history,visited=audit(session,control_path/'snapshots',steps,manual)
        frames,samples=audit_frames(session,visited)
        report.update(status='SCRUBPRESENT049_PASS',temporary_client_preview_verified=True,wheel_preview_verified=manual,
                      frame_capture_verified=True,presentation_receipts=len(frames),frames=frames,sample_frames=samples,human_visual_confirmation=False,
                      roots=len(history),visits=visited,rendered_frames=len(visited),unit_observations=14*(len(history)+len(visited)),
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
