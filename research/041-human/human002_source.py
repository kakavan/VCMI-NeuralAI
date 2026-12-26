#!/usr/bin/env python3
"""HUMAN002 pinned source import and semantic replay validation."""
from pathlib import Path
import json
from import_human041 import read_archive,parse_actions,need,digest,encoded,atomic
from native_replay042 import events
from human045 import choose,canonical
SOURCE_SHA='b28ccd3a6310e5c6c9e9966ad39ae72b0542792b0c9841672e461198efe282f4'
PREFIX='castle-commit049/r30.2-a86sw5ob/'
MODEL='d566d42c45f0e55c05ce89814dfb33941abb4bbc1ca1f091c639200728ad6d1e'
ROOTS=((5,'tempo_wait'),(11,'crusader_screen'),(15,'griffin_screen'),(54,'retaliation_consume'),(76,'weak_griffin_bait'),(78,'champion_followup'))

def native(raw):
    return [canonical(l) for l in events(raw) if l.startswith(('ACTION ','HIT '))]

class Source:
    def __init__(self,path):
        need(digest(path.read_bytes())==SOURCE_SHA,'HUMAN001 archive SHA256')
        files=read_archive(path);m=json.loads(files['manifest.json'])
        listed={x['path']:x for x in m['files']}
        need(m['exit_code']==0 and len(m['files'])==len(listed)==565 and set(files)==set(listed)|{'manifest.json'},'source manifest coverage')
        for k,r in listed.items():need(len(files[k])==r['bytes'] and digest(files[k])==r['sha256'],'source manifest '+k)
        self.files={k[len(PREFIX):]:v for k,v in files.items() if k.startswith(PREFIX)}
        f=self.files;self.report=json.loads(f['report.json'])
        r=self.report
        need(r['status']=='INTERACTIVE049_COMPLETE' and r['model_id']=='RANGED-H1' and r['model_sha256']==MODEL and r['rewinds']==0 and r['terminal'],'source game identity')
        self.raw=f['branch-actions.txt'];need(digest(self.raw)==r['branch_sha256'],'source journal hash')
        self.steps=parse_actions(self.raw);self.native=native(self.raw)
        self.bounds=[i for i,l in enumerate(self.native) if l.startswith('ACTION ')]
        self.ai=[json.loads(l) for l in f['branch-decisions.jsonl'].splitlines()]
        need(len(self.steps)==len(self.bounds)==92 and len(self.ai)==44 and sum(x['side']==0 for x in self.steps)==48,'source action coverage')
        need(f['branch-decisions.jsonl']==f['all-decisions.jsonl'],'source active/raw AI parity')
        self.ai_by_step={}
        serial=[0,0]
        self.rounds=[]
        for i,s in enumerate(self.steps,1):
            side=s['side'];serial[side]+=1
            q=f'snapshots/{i}/'
            need(f[q+'accepted.txt']==b'1\n','source native accepted')
            rnd,actor=map(int,f[q+'before.txt'].decode().splitlines()[0].split())
            need(actor==s['actor'] and rnd>=1,'source before-action actor')
            self.rounds.append(rnd)
            if side==1:
                n=serial[1];d=self.ai[n-1];raw=f[f'bridge/request-{n}.json'];req=json.loads(raw)
                e=d['evidence'];h=e['hybrid']
                need(d['serial']==req['serial']==n and d['branch_step']==i and req['side']==1 and req['round']==rnd,'source AI request identity')
                need(digest(raw)==d['request_sha256'] and d['chosen']==e['chosen']==int(f[f'bridge/reply-{n}.txt']),'source AI reply identity')
                need(h['mode']=='RANGED-H1' and h['natural']==h['actual'],'source unmodified strategy')
                facts=dict(actor=d['actor'],stacks=h['actual']['stacks'],actions={str(a['id']):a for a in h['legal']})
                need(set(facts['actions'])==set(map(str,req['graph']['active_action_ids'])),'source AI menu coverage')
                need(choose(s,facts)==d['chosen'],'source AI native mapping')
                self.ai_by_step[i]=d
        for step,label in ROOTS:need(self.steps[step-1]['side']==0,'human root side')
    def plan(self):
        return dict(archive_sha256=SOURCE_SHA,source_report=self.report,roots=[dict(step=i,label=l) for i,l in ROOTS],
            steps=[dict(s,round=self.rounds[i],ai_request_sha256=self.ai_by_step[i+1]['request_sha256'] if i+1 in self.ai_by_step else None) for i,s in enumerate(self.steps)],
            native_sha256=digest(encoded(self.native)),initial_sha256=digest(self.files['battle/castle-initial.txt']))
    def check(self,step,raw,payload,q,facts,n):
        need(1<=step<=len(self.steps),'unexpected extra decision')
        r=self.steps[step-1];observed=native(raw);expected=self.native[:self.bounds[step-1]]
        if observed!=expected:
            k=next((i for i,(a,b) in enumerate(zip(observed,expected)) if a!=b),min(len(observed),len(expected)))
            raise ValueError(f'native prefix mismatch at step {step}, event {k+1}; expected={expected[k:k+1]!r}; actual={observed[k:k+1]!r}')
        need(q['side']==r['side'] and q['round']==self.rounds[step-1] and facts['actor']==f"{r['side']}:{r['actor']%7}",'source actor/round at '+str(step))
        counts={v['id']:v for v in facts['stacks']}
        for stack in r['stacks']:
            k=f"{stack['side']}:{stack['slot']}"
            actual=counts.get(k);count=stack['count']
            need((actual is not None)==(count>0),'source live stack '+k)
            if actual is not None:
                v=dict(zip(facts['stack_columns'],actual['stats']))
                need(v['Qty']==count,'source count '+k)
                from human045 import native_hex
                hs=actual['hexes'];head=max(hs) if stack['side']==0 else min(hs)
                need(native_hex(head)==stack['hex'],'source occupied head '+k)
        aid=choose(r,facts)
        if r['side']==1:
            d=self.ai_by_step[step]
            original=self.files[f'bridge/request-{n}.json']
            need(payload==original,'original defender request bytes mismatch at '+str(step)+' expected '+digest(original)+' actual '+digest(payload))
            need(aid==d['chosen'],'original defender choice mismatch')
        return aid
    def finish(self,out,z):
        raw=(out/'battle/actions.txt').read_bytes()
        need(native(raw)==self.native,'complete native ACTION/HIT mismatch')
        need((out/'initial.txt').read_bytes()==self.files['battle/castle-initial.txt'],'initial formation mismatch')
        actual=(out/'terminal.txt').read_text().splitlines();expected=self.files['battle/castle-terminal.txt'].decode().splitlines()
        need(actual[0]==expected[0] and sorted(actual[1:])==sorted(expected[1:]),'native terminal stack/position mismatch')
        need(z['terminal']==self.report['outcome'] and z['decisions']==92,'source terminal arithmetic mismatch')
