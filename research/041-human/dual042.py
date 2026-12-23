#!/usr/bin/env python3
"""First terminal branch pilot: fixed B13 root, identical frozen G0031 B continuation on both sides."""
import argparse
import fcntl
import importlib.util
import json
import os
from pathlib import Path
import re
import sys
import time
from branch042 import setup
from native_replay042 import ProcessAPI,stop_group
from import_human041 import atomic,digest,encoded,need,ACTION,STACK,QTY,NAMES

MODEL_SHA='0c471bc85ff9c0cbac2c7ac62a34c478faf4d49885fe05aef1feb03d8f2db1bd'

class Headless(ProcessAPI):
    def run(self,args,**kw):
        # trainer021 also launches a separate --version probe before Popen.
        kw['env']=dict(kw['env'],LD_LIBRARY_PATH=os.environ['LD_LIBRARY_PATH'])
        return super().__getattr__('run')(args,**kw)

    def Popen(self,args,**kw):
        kw['env']=dict(kw['env'],SDL_VIDEODRIVER='dummy',SDL_AUDIODRIVER='dummy',LD_LIBRARY_PATH=os.environ['LD_LIBRARY_PATH'])
        return super().Popen([*args,'--headless'],**kw)

def read_log(bp):
    p=bp/'actions.txt'
    raw=p.read_bytes() if p.exists() else b''
    if raw and not raw.endswith(b'\n'):raw=raw[:raw.rfind(b'\n')+1]
    lines=raw.decode().splitlines()
    need('AUTO' not in lines and not any(l.startswith('PROMPT ') for l in lines),'unexpected human or autofight')
    return raw,[l.split(' | ')[0] for l in lines if l.startswith('ACTION ')]

def check_actions(bp,bridge,sent):
    raw,lines=read_log(bp)
    need(len(lines)<=len(sent),'unrequested engine action')
    for line,(side,serial,aid) in zip(lines,sent):
        f=bridge/f'side-{side}'/f'accepted-{serial}.txt'
        need(f.is_file() and line=='ACTION '+f.read_text().strip()+' valid=1','engine choice not accepted')
        m=ACTION.fullmatch(line)
        need(m is not None and int(m[1])==side,'action identity')
    return raw,lines

def terminal(bp,values):
    lines=(bp/'castle-terminal.txt').read_text().splitlines()
    winner,kind=map(int,lines[0].split())
    need(winner in (0,1) and kind==0,'terminal winner/type')
    need((bp/'B13.result').read_text().splitlines()[0]==lines[0],'terminal result header')
    seen=set();counts=[[0]*7 for _ in range(2)]
    for line in lines[1:]:
        m=STACK.fullmatch(line);need(m is not None,'terminal stack record')
        uid,side,name,count,hexid=m.groups();uid=int(uid);side=int(side);count=int(count)
        need(0<=uid<14 and uid not in seen and side==uid//7 and name==NAMES[uid%7] and 0<=count<=QTY[uid%7],'terminal stack identity')
        seen.add(uid);counts[side][uid%7]=count
    need(seen==set(range(14)) and not any(counts[1-winner]) and any(counts[winner]),'terminal count coverage')
    start=sum(q*v for q,v in zip(QTY,values));remaining=[sum(q*v for q,v in zip(c,values)) for c in counts]
    return dict(winner=winner,final_counts=counts,initial_value=start,remaining_value=remaining,loss_pct=[100*(start-x)/start for x in remaining])

def run(root,bin,trainer,P,model,plan,files,choices,mode,rep,td):
    out=root/'castle-dual042'/trainer.stamp();out.mkdir(parents=True,mode=0o700)
    bridge=out/'bridge';bridge.mkdir()
    for s in (0,1):(bridge/f'side-{s}').mkdir()
    bp=out/'battle';sent=[];serial=[1,1];records=[];proc=None;start=time.monotonic();last=start
    ref=json.loads(files['bridge/request-1.json']);values=ref['creature_values']
    original_first=next(l for l in files['battle/actions.txt'].decode().splitlines() if l.startswith('ACTION ')).split(' | ')[0]
    report=dict(mode=mode,repeat=rep,run=str(out),status='STARTING',training_labels=0,model_sha256=MODEL_SHA,root_step=2)
    old={k:os.environ.get(k) for k in ('VCMI_CASTLE_NATIVE','VCMI_CASTLE_DUAL')}
    try:
        os.environ['VCMI_CASTLE_NATIVE']=str(bridge);os.environ['VCMI_CASTLE_DUAL']='1'
        proc=trainer.start('B13','MMAI',bp,cases=td/'cases',b=bin)
        while True:
            need(time.monotonic()-start<1800 and time.monotonic()-last<90,'dual timeout')
            raw,lines=check_actions(bp,bridge,sent)
            if proc.poll() is not None:break
            if len(lines)<len(sent):time.sleep(.02);continue
            ready=[s for s in (0,1) if (bridge/f'side-{s}'/f'request-{serial[s]}.json').is_file()]
            if not ready:time.sleep(.02);continue
            need(len(ready)==1,'simultaneous action requests')
            s=ready[0];n=serial[s];folder=bridge/f'side-{s}';payload=(folder/f'request-{n}.json').read_bytes();q=json.loads(payload)
            need(q['serial']==n and q['side']==s and q['creature_values']==values and q['start_total']==ref['start_total'],'request identity')
            need((bp/'castle-initial.txt').read_bytes()==files['battle/castle-initial.txt'],'initial proof')
            text=(folder/f'render-{n}.txt').read_text()
            g=json.loads(P.normalize(json.dumps(q['graph'],allow_nan=False).encode()))
            row=dict(side=s,round=q['round'],values=q['values'],legal_ids=g['active_action_ids'],action_types=q['action_types'],slots={k:P.cells(text,k) for k in P.ROWS})
            need(0<=row['round']<30,'round cap')
            facts=P.scene(g,row,P.board_rows(text),P.NAMES,set(row['legal_ids']))
            counts=[[int(v or 0) for v in x[:7]] for x in row['slots']['Qty']]
            need(row['values']==[1000*sum(c*v for c,v in zip(x,values))//q['start_total'] for x in counts],'quantity/value mismatch')
            hist=P.previous(raw.decode(),values,q['start_total'])
            need(len(hist)==len(sent),'history length')
            x=P.matrix(g,row);need(x.shape[1]==901,'feature width')
            if not sent:
                need(s==0 and facts['actor']=='0:6','original first actor')
                ids=[a for a in row['legal_ids'] if row['action_types'][str(a)]==0]
                need(len(ids)==1,'original WAIT unavailable');a=ids[0]
            elif len(sent)==1:
                need(s==1 and lines==[original_first] and payload==files['bridge/request-1.json'],'original branch root mismatch')
                a=choices[mode]
                print('DUAL042_ROOT_MATCH',mode,rep,a,flush=True)
            else:
                z=P.forecasts(x,model);a=P.greedy(row,hist,z,P.tactics(g,row))
            need(a in row['legal_ids'],'illegal selected ID')
            record=dict(step=len(sent)+1,side=s,serial=n,chosen=a,request_sha256=digest(payload),actor=facts['actor'],action=facts['actions'][str(a)],round=q['round'],values=q['values'])
            records.append(record)
            with (out/'decisions.jsonl').open('ab') as f:f.write(encoded(record)+b'\n')
            atomic(folder/f'reply-{n}.txt',(str(a)+'\n').encode());sent.append((s,n,a));serial[s]+=1;last=time.monotonic()
            if len(sent)%20==0:print('DUAL042_PROGRESS',mode,rep,len(sent),row['values'],flush=True)
        raw,lines=check_actions(bp,bridge,sent)
        need(proc.returncode==0 and len(lines)==len(sent) and len(sent)>2 and all(n>1 for n in serial),'incomplete dual game')
        need('CASTLE_NATIVE_FAILED' not in (bp/'console.log').read_text(errors='replace'),'native failure')
        report.update(status='TERMINAL_OBSERVED',decisions=len(sent),side_decisions=[n-1 for n in serial],decision_sha256=digest(encoded(records)),action_sha256=digest(encoded(lines)),terminal=terminal(bp,values))
    except (OSError,ValueError,RuntimeError,KeyError,IndexError) as e:
        report.update(status='FAILED',error=str(e));print('DUAL042_FAILED',str(e),flush=True)
    finally:
        if proc is not None:stop_group(proc)
        for k,v in old.items():
            if v is None:os.environ.pop(k,None)
            else:os.environ[k]=v
        atomic(out/'report.json',encoded(report));print('DUAL042_RESULT',json.dumps(report),flush=True)
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',type=Path,required=True);p.add_argument('--bin',type=Path,required=True);p.add_argument('--archive',type=Path,required=True);p.add_argument('--runtime',type=Path,help='verified portable DUAL042 runtime directory');a=p.parse_args()
    root=a.root.resolve();bin=a.bin.resolve();plan,files,choices,_,_=setup(a.archive)
    runtime=a.runtime.resolve() if a.runtime else None
    if runtime:
        need(bin==runtime/'bin','runtime binary directory mismatch')
        need((runtime/'SHA256SUMS').is_file(),'runtime manifest missing; verify before launch')
    need(all((bin/k).is_file() and not (bin/k).is_symlink() for k in ('vcmiclient','vcmiserver','libvcmi.so')),'private dual executables/facade required')
    os.environ['LD_LIBRARY_PATH']=str(bin)+(':'+os.environ['LD_LIBRARY_PATH'] if os.environ.get('LD_LIBRARY_PATH') else '')
    sys.path.insert(0,str((runtime/'native-docs' if runtime else root/'programs/vcmi-native039-docs')/'research/039-native'))
    import play_native039 as P
    weight=(runtime/'weights.json' if runtime else root/'models/CASTLE/G0031-B/weights.json');need(digest(weight.read_bytes())==MODEL_SHA,'frozen model identity')
    model=P.load(weight)
    td=runtime/'trainer021' if runtime else root/'trainer021';sys.path.insert(0,str(td))
    spec=importlib.util.spec_from_file_location('trainer021_original',td/'trainer.py')
    trainer=importlib.util.module_from_spec(spec);spec.loader.exec_module(trainer);trainer.sp=Headless()
    if runtime:trainer.PROFILE=runtime/'profile'
    trainer.check(td/'cases/B13')
    print('DUAL042_CASE_VERIFIED',td/'cases/B13',flush=True)
    base=root/'castle-dual042';base.mkdir(exist_ok=True)
    with (base/'campaign.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        reports=[];summary=base/f'campaign-{trainer.stamp()}.json';status='FAILED_OR_INTERRUPTED'
        try:
            for mode in ('control','wait','defend'):
                for rep in (1,2):
                    z=run(root,bin,trainer,P,model,plan,files,choices,mode,rep,td);reports.append(z);need(z['status']=='TERMINAL_OBSERVED','terminal pilot failed')
                need(all(reports[-1][k]==reports[-2][k] for k in ('decision_sha256','action_sha256','terminal')),'nonrepeatable terminal branch')
            status='DUAL_PILOT_PASS'
        finally:
            atomic(summary,encoded(dict(status=status,reports=reports,training_labels=0,full_state_verified=False,model_sha256=MODEL_SHA,binary_sha256={k:digest((bin/k).read_bytes()) for k in ('vcmiclient','vcmiserver','libvcmi.so')})))
            print('DUAL042_SUMMARY',summary,status,flush=True)
    return 0
if __name__=='__main__':raise SystemExit(main())
