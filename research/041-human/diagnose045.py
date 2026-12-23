#!/usr/bin/env python3
"""Read-only diagnostic of failed REPLAY045 prefixes; no engine launch."""
import argparse
import difflib
import json
from pathlib import Path
from import_human041 import read_archive,digest,need
from replay042 import load
from native_replay042 import events
from human045 import canonical

ARCHIVES={
'0302c60da9e6f3a380da8bb745664a9ebbd1a3fc7929abe2d700211648ec4c89':'castle-native039-20261223-160327-1131c6.tar.gz',
'466522c7ee509df0d8fbd90fc9920823b62bbac5e711a2c7279a5c6f554513a9':'castle-native039-20261223-162913-b2548f.tar.gz'}

def relevant(raw):
    return [l for l in events(raw) if l.startswith(('ACTION ','HIT '))]

def diagnose(root,r):
    archive=root/'archives'/ARCHIVES[r['battle_id']]
    plan=load(archive);need(plan['battle_id']==r['battle_id'],'archive identity')
    files=read_archive(archive)
    run=Path(r['run']).resolve()
    need(run.is_relative_to((root/'castle-replay045').resolve()),'run location')
    original=relevant(files['battle/actions.txt'])
    step=r['next_step'];bounds=[i for i,l in enumerate(original) if l.startswith('ACTION ')]
    expected=original[:bounds[step-1]]
    actual=relevant((run/'battle/actions.txt').read_bytes())
    e=list(map(canonical,expected));a=list(map(canonical,actual))
    print('BATTLE',r['battle_id'],'STEP',step,'EXPECTED_EVENTS',len(e),'ACTUAL_EVENTS',len(a),flush=True)
    first=next((i for i,(x,y) in enumerate(zip(e,a)) if x!=y),min(len(e),len(a)))
    print('FIRST_DIFFERENCE_EVENT',first+1)
    for i in range(max(0,first-2),min(max(len(e),len(a)),first+4)):
        print('EVENT',i+1)
        print('EXPECTED',expected[i] if i<len(expected) else '<end>')
        print('ACTUAL',actual[i] if i<len(actual) else '<end>')
    for tag,i,j,k,l in difflib.SequenceMatcher(a=e,b=a,autojunk=False).get_opcodes():
        if tag!='equal':print('DIFF',tag,'expected',i+1,j,'actual',k+1,l)
    print('ORIGINAL_ACTIONS_NEAR_FAILURE',json.dumps(plan['steps'][max(0,step-4):step],ensure_ascii=False))
    records=[json.loads(l) for l in (run/'decisions.jsonl').read_text().splitlines()]
    print('LAST_DECISIONS',json.dumps(records[-4:],ensure_ascii=False))
    for side in (0,1):
        count=sum(x['side']==side for x in records)
        folder=run/'bridge'/f'side-{side}'
        for n in sorted({count,count+1}-{0}):
            f=folder/f'request-{n}.json'
            if not f.is_file():continue
            raw=f.read_bytes();q=json.loads(raw)
            print('REQUEST',side,n,digest(raw),'round',q['round'],'values',q['values'],'legal_count',len(q['graph']['active_action_ids']))
            if side==1 and f'bridge/request-{n}.json' in files:
                print('ARCHIVED_REQUEST',digest(files[f'bridge/request-{n}.json']))
            for name in (f'reply-{n}.txt',f'accepted-{n}.txt'):
                p=folder/name
                if p.is_file(): print(name,p.read_text().strip())
    print('DIAGNOSTIC_END',flush=True)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',type=Path,required=True);p.add_argument('--campaign',type=Path,required=True);a=p.parse_args()
    root=a.root.resolve();c=json.loads(a.campaign.read_bytes())
    need(c['status']=='REPLAY045_PARTIAL','expected partial replay campaign')
    for r in c['reports']:
        if r['status']=='FAILED':diagnose(root,r)
if __name__=='__main__':main()
