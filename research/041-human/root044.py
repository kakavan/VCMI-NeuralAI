#!/usr/bin/env python3
"""ROOT044: restore a later archived position before terminal continuation."""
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
from native_replay042 import ProcessAPI,stop_group,events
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

def run(root,bin,trainer,P,model,plan,files,choices,mode,rep,td,root_step):
    out=root/'castle-dual042'/trainer.stamp();out.mkdir(parents=True,mode=0o700)
    bridge=out/'bridge';bridge.mkdir()
    for s in (0,1):(bridge/f'side-{s}').mkdir()
    bp=out/'battle';sent=[];serial=[1,1];records=[];proc=None;start=time.monotonic();last=start
    ref=json.loads(files['bridge/request-1.json']);values=ref['creature_values']
    archived=events(files['battle/actions.txt'])
    bound=[i for i,l in enumerate(archived) if l.startswith('ACTION ')]
    need(2<=root_step<=len(bound),'root step range')
    steps=plan['steps']
    need(steps[root_step-1]['side']==1,'pilot requires recorded AI root')
    need(all(x['side']==1 or x['native_type'] in (6,7) for x in steps[:root_step-1]),'pilot supports human WAIT/DEFEND prefix only')
    expected=[l for l in archived[:bound[root_step-1]] if l.startswith(('ACTION ','HIT '))]
    root_serial=sum(x['side']==1 for x in steps[:root_step])
    root_raw=files[f'bridge/request-{root_serial}.json']
    report=dict(mode=mode,repeat=rep,run=str(out),status='STARTING',training_labels=0,model_sha256=MODEL_SHA,root_step=root_step,root_request_sha256=digest(root_raw),battle_id=plan["battle_id"])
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
            step=len(sent)+1
            if step<=root_step:
                observed=[l for l in events(raw) if l.startswith(('ACTION ','HIT '))]
                # A request occurs before its ACTION log entry. All prior accepted actions
                # and hits must equal the recorded prefix, excluding UI-only prompts.
                if step==root_step:
                    need(observed==expected,'recorded root action/hit prefix mismatch')
                else:
                    earlier=[l for l in archived[:bound[step-1]] if l.startswith(('ACTION ','HIT '))]
                    need(observed==earlier,'recorded action/hit prefix mismatch')
                xref=steps[step-1]
                need(s==xref['side'] and facts['actor']==f"{s}:{xref['actor']%7}",'recorded actor mismatch')
                if s==1:
                    need(payload==files[f'bridge/request-{n}.json'] and xref['chosen'] in row['legal_ids'],'archived AI observation mismatch')
                if step==root_step:
                    need(payload==root_raw,'root graph mismatch')
                    a=choices[mode]
                    print('ROOT044_ROOT_MATCH',root_step,mode,rep,a,flush=True)
                elif s==1:a=xref['chosen']
                else:
                    kind={6:0,7:1}[xref['native_type']]
                    ids=[i for i in row['legal_ids'] if row['action_types'][str(i)]==kind]
                    need(len(ids)==1,'unique recorded human action unavailable');a=ids[0]
            else:
                z=P.forecasts(x,model);a=P.greedy(row,hist,z,P.tactics(g,row))
            need(a in row['legal_ids'],'illegal selected ID')
            record=dict(step=len(sent)+1,side=s,serial=n,chosen=a,request_sha256=digest(payload),actor=facts['actor'],action=facts['actions'][str(a)],round=q['round'],values=q['values'])
            records.append(record)
            with (out/'decisions.jsonl').open('ab') as f:f.write(encoded(record)+b'\n')
            atomic(folder/f'reply-{n}.txt',(str(a)+'\n').encode());sent.append((s,n,a));serial[s]+=1;last=time.monotonic()
            if len(sent)%20==0:print('DUAL042_PROGRESS',mode,rep,len(sent),row['values'],flush=True)
        raw,lines=check_actions(bp,bridge,sent)
        need(proc.returncode==0 and len(lines)==len(sent) and len(sent)>root_step and all(n>1 for n in serial),'incomplete dual game')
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

