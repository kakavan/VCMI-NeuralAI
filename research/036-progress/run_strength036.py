#!/usr/bin/env python3
"""Strength-first staged experiment; no self-play weights changed."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import time
import warmfit as W
import exam
import castle_publish009 as pub

HERE=Path(__file__).resolve().parent

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,required=True)
    p.add_argument('--run',required=True)
    p.add_argument('--workers',type=int,default=8)
    a=p.parse_args()
    W.require(a.run.replace('-','').replace('_','').isalnum() and 1<=a.workers<=8,'run/workers')
    root=a.root.resolve();state=W.state_dir(root);out=W.out_dir(root)
    W.require((state/'STOP').exists(),'stop self-play first')
    with exam.exclusive(state/'night.lock'):
        meta=W.latest(state);n=meta['generation'];W.require(n>=30,'G0030 required')
        session=out/f'campaign-{a.run}';session.mkdir(parents=True,exist_ok=True)
        snapshot=session/'snapshot.json'
        identity=dict(generation=n,teams={t:{k:v[k] for k in ('model_sha256','corpus_sha256')} for t,v in meta['teams'].items()})
        if snapshot.exists():W.require(json.loads(snapshot.read_text())==identity,'self-play checkpoint changed')
        else:snapshot.write_text(json.dumps(identity,indent=2)+'\n')
    def check():
        W.require((state/'STOP').exists() and W.latest(state)==meta,'self-play state changed')
    def run(script,*args):
        check()
        print('PROGRESS_STAGE',script,*args,flush=True)
        subprocess.run([sys.executable,'-u',str(HERE/script),'--root',str(root),*map(str,args)],check=True)
        check()
    def publish(path,name):
        raw=path.read_bytes()
        pub.PREFIX='research/castle/progress036'
        remote=f'{pub.PREFIX}/{a.run}/{name}.json'
        try:
            commit=pub.publish(HERE,remote,raw)
            print('PROGRESS_GITHUB_PUBLISHED',name,commit,remote,flush=True)
        except (OSError,ValueError,subprocess.SubprocessError) as e:
            print('PROGRESS_GITHUB_PENDING',name,repr(e),flush=True)
    def tournament(label,candidates,seeds=16):
        name=f'{a.run}-{label}'
        args=['--run',name,'--workers',a.workers,'--seeds',seeds]
        for c in candidates:args+=['--candidate',c]
        run('exam.py',*args)
        publish(out/f'exam-{name}'/'report.json',label)
    tournament('smoke',['g06=gen:6'],1)
    historical=[f'g{i:02d}=gen:{i}' for i in sorted({6,10,20,30,n})]
    tournament('history',historical)
    with exam.exclusive(state/'night.lock'):
        run('seed_probe.py')
        publish(out/f'seed-probe-G{n:04d}.json','seed-probe')
        warm=out/'candidates'/f'{a.run}-warm-G{n:04d}'
        if not warm.exists():run('warmfit.py','--name',f'{a.run}-warm')
        info=json.loads((warm/'candidate.json').read_text())
        W.require(info['from_generation']==n-1 and info['corpus_generation']==n and info['epochs']==W.WARM_EPOCHS and info['lr']==W.WARM_LR,'warm candidate identity')
        for t,v in info['teams'].items():
            W.require(v['corpus_sha256']==meta['teams'][t]['corpus_sha256'] and v['previous_sha256']==W.T.digest(W.generation_weights(state,n-1,t)) and v['model_sha256']==W.T.digest(warm/t/'weights.json'),'warm candidate hash')
        publish(warm/'candidate.json','warm-candidate')
    tournament('warm-compare',[f'previous=gen:{n-1}',f'cold=gen:{n}',f'warm=dir:{warm}'])
    print('PROGRESS_COMPLETE',a.run,'generation',n,'self-play remains stopped; no promotion',flush=True)

if __name__=='__main__':main()
