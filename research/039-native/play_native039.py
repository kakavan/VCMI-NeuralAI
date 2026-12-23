#!/usr/bin/env python3
"""Native GUI experiment; original Castle five-network inference, no browser or Qwen."""
import argparse
import gzip
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tarfile
import time
import secrets
import hashlib

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'036-progress'))
import warmfit as W
from castle_common import ROWS,cells,KNOWLEDGE
from castle_team007 import matrix,forecasts,load,digest
from castle_tactics007 import tactics
from castle_context011 import scene,board_rows
from canonical031 import normalize
from greedy import greedy

SHA='0c471bc85ff9c0cbac2c7ac62a34c478faf4d49885fe05aef1feb03d8f2db1bd'
NAMES=[x['upgrade'] for x in KNOWLEDGE['levels']]
QTY=[100,70,50,30,20,10,5]
# Existing server action log stores full pre-action stack quantities.
STACK=re.compile(r'^(\d+):([01]):core:([A-Za-z0-9_]+):(-?\d+)@(-?\d+)$')

def require(ok,msg):
    if not ok:raise ValueError(msg)

def previous(log,values,total):
    require(total==2*sum(q*v for q,v in zip(QTY,values)) and total>0,'native initial value scale')
    rows=[]
    for line in log.splitlines():
        if line=='AUTO':raise ValueError('autofighting not allowed')
        if not line.startswith('ACTION '):continue
        parts=line.split(' | ')
        require(parts[0].endswith('valid=1'),'invalid recorded action')
        seen=set();counts=[[0]*7 for _ in range(2)]
        for item in parts[1:]:
            m=STACK.fullmatch(item.strip())
            require(m is not None,'native action stack record')
            uid,side,name,count,hexid=m.groups()
            require(uid not in seen and name in NAMES and int(count)>=0,'unexpected creature/quantity')
            seen.add(uid)
            counts[int(side)][NAMES.index(name)]+=int(count)
        require(parts[1:],'missing pre-action stacks')
        if not rows:require(counts==[QTY,QTY],'not mirrored on first action')
        rows.append(dict(values=[1000*sum(q*v for q,v in zip(c,values))//total for c in counts]))
    return rows

def select(req,text,actions,model):
    graph=json.loads(normalize(json.dumps(req['graph'],allow_nan=False).encode()))
    row=dict(side=req['side'],round=req['round'],values=req['values'],
             legal_ids=graph['active_action_ids'],action_types=req['action_types'],
             slots={k:cells(text,k) for k in ROWS})
    require(row['side']==1 and 0<=row['round']<30,'native defender/round')
    require(set(row['action_types'].values())<=set(range(5)),'native action types')
    facts=scene(graph,row,board_rows(text),NAMES,set(row['legal_ids']))
    vals=req['creature_values'];total=req['start_total']
    require(len(vals)==7 and all(type(v) is int and v>0 for v in vals),'native creature values')
    counts=[[int(v or 0) for v in s[:7]] for s in row['slots']['Qty']]
    require(row['values']==[1000*sum(q*v for q,v in zip(c,vals))//total for c in counts],'native graph value disagreement')
    hist=previous(actions,vals,total)
    x=matrix(graph,row)
    require(x.shape[1]==901,'native feature width')
    z=forecasts(x,model)
    a=greedy(row,hist,z,tactics(graph,row))
    require(a in row['legal_ids'],'native chosen legality')
    return a,dict(serial=req['serial'],round=row['round'],history=len(hist),values=row['values'],actor=facts['actor'],chosen=a,action=facts['actions'][str(a)],features=x.shape[1])

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,required=True);p.add_argument('--bin',type=Path,required=True)
    p.add_argument('--weights',type=Path,required=True)
    a=p.parse_args();root=a.root.resolve();binary=a.bin.resolve()
    require(digest(a.weights)==SHA,'G0031 B hash')
    model=load(a.weights)
    require(model['MOVE'][0].shape[0]==901,'checkpoint input width')
    trainer_dir=root/'trainer021'
    spec=importlib.util.spec_from_file_location('trainer021_original',trainer_dir/'trainer.py')
    trainer=importlib.util.module_from_spec(spec);sys.path.insert(0,str(trainer_dir));spec.loader.exec_module(trainer)
    # Choose only a recorded open-field battle between two heroes. No neutral army or siege.
    candidates=[]
    for key in trainer.REF:
        case=trainer_dir/'cases'/key
        if not case.is_dir():continue
        n,left,right,h,k,t=map(int,(case/'start.args').read_text().split()[:6])
        if h>=0 and k>=0 and h==left and k==right and t<0:candidates.append(key)
    require(candidates,'no two-hero field case in trainer021')
    key=candidates[0];trainer.check(trainer_dir/'cases'/key)
    run=root/'castle-native039'/trainer.stamp();run.mkdir(parents=True,mode=0o700)
    bridge=run/'bridge';bridge.mkdir()
    weight=run/'weights.json';shutil.copy2(a.weights,weight);require(digest(weight)==SHA,'copied model hash')
    report=dict(status='STARTING',candidate='G0031 B',model_sha256=SHA,source_case=key,experimental=True,training=False,engine='5f7a0bc-native')
    print('CASTLE_NATIVE_SESSION',run,'source case',key,flush=True)
    attempt=run/'battle'
    os.environ['VCMI_CASTLE_NATIVE']=str(bridge)
    # trainer.start verifies old saved input; dedicated native mode replaces armies after load.
    proc=None;serial=1;seen=0
    try:
        proc=trainer.start(key,'MMAI',attempt,cases=trainer_dir/'cases',b=binary)
        print('CASTLE_NATIVE_GAME_STARTED',proc.pid,flush=True)
        while proc.poll() is None:
            req=bridge/f'request-{serial}.json'
            if not req.exists():time.sleep(.03);continue
            raw=req.read_bytes();data=json.loads(raw)
            require(data['serial']==serial,'request sequence')
            proof=attempt/'castle-initial.txt'
            require(proof.is_file(),'missing mirrored army proof')
            expected=[list(map(int,l.split())) for l in proof.read_text().splitlines()]
            require(len(expected)==7 and [r[:2] for r in expected]==[[i,q] for i,q in enumerate(QTY)],'initial proof')
            text=(bridge/f'render-{serial}.txt').read_text()
            log=(attempt/'actions.txt').read_text()
            chosen,evidence=select(data,text,log,model)
            evidence['request_sha256']=hashlib.sha256(raw).hexdigest()
            with (bridge/'decisions.jsonl').open('a') as f:f.write(json.dumps(evidence,ensure_ascii=False)+'\n')
            tmp=bridge/f'reply-{serial}.tmp';tmp.write_text(str(chosen)+'\n');tmp.replace(bridge/f'reply-{serial}.txt')
            seen+=1;serial+=1
            if seen==1 or seen%10==0:print('CASTLE_NATIVE_AI_ACTION',seen,chosen,evidence['actor'],flush=True)
        logs=(attempt/'actions.txt').read_text() if (attempt/'actions.txt').exists() else ''
        console=(attempt/'console.log').read_text(errors='replace') if (attempt/'console.log').exists() else ''
        result=attempt/(key+'.result')
        report.update(exit_code=proc.returncode,model_decisions=seen,initial_proof=(attempt/'castle-initial.txt').is_file(),
                      result_present=result.is_file(),manual='PROMPT ' in logs and '\nAUTO\n' not in '\n'+logs+'\n',
                      fallback=bool(re.search(r'falling back to BattleAI|fallback to BattleAI|CASTLE_NATIVE_FAILED',console,re.I)),
                      model_unchanged=digest(weight)==digest(a.weights)==SHA)
        report['status']='NATIVE_EXPERIMENT_COMPLETE' if proc.returncode==0 and seen and report['initial_proof'] and report['result_present'] and report['manual'] and not report['fallback'] and report['model_unchanged'] else 'UNVERIFIED_OR_INCOMPLETE'
    except BaseException as e:
        report.update(status='FAILED',error=repr(e),model_decisions=seen)
        (bridge/'ERROR').write_text(repr(e))
        if proc and proc.poll() is None:
            proc.terminate()
            try:proc.wait(timeout=10)
            except Exception:proc.kill();proc.wait()
        raise
    finally:
        os.environ.pop('VCMI_CASTLE_NATIVE',None)
        (run/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
        archives=root/'archives';archives.mkdir(exist_ok=True)
        archive=archives/f'castle-native039-{run.name}.tar.gz'
        with tarfile.open(archive,'w:gz') as tar:
            for name in ('report.json','bridge'):
                tar.add(run/name,arcname=name)
            if attempt.exists():
                for x in attempt.iterdir():
                    if x.is_file() and not x.is_symlink():tar.add(x,arcname='battle/'+x.name)
        print('CASTLE_NATIVE_RESULT',json.dumps(report,ensure_ascii=False),flush=True)
        print('CASTLE_NATIVE_ARCHIVE',archive,digest(archive),flush=True)
    return 0 if report['status']=='NATIVE_EXPERIMENT_COMPLETE' else 1

if __name__=='__main__':raise SystemExit(main())
