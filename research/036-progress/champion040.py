#!/usr/bin/env python3
"""CHAMPION040: frozen strongest Castle pair, new validated data, warm/cold exam."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import numpy as np
import warmfit as W
import exam040 as E
from castle_ab007 import append_experience,batch_score
from castle_data007 import read_batch
from castle_validate007 import accepted_report,validate
from castle_night004 import dump,archive,GIB
from castle_selfplay011 import reserve
import castle_publish009 as pub

HERE=Path(__file__).resolve().parent
PARENTS={'A':(20,'4b3414160171844d3d564c645dfc79a5c1c88cdefcc7a7ea86767a6d1e60766a'),
         'B':(31,'0c471bc85ff9c0cbac2c7ac62a34c478faf4d49885fe05aef1feb03d8f2db1bd')}
def check(ok,msg): W.require(ok,msg)
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,required=True)
    p.add_argument('--batches',type=int,default=4)
    a=p.parse_args()
    check(1<=a.batches<=16,'batches 1..16')
    root=a.root.resolve();state=W.state_dir(root)
    base=root/'data/factions/castle/champion040';base.mkdir(parents=True,exist_ok=True)
    with E.exclusive(base/'campaign.lock'):
        check(not (base/'STOP').exists(),'CHAMPION040 STOP exists')
        session=time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+'-'+str(os.getpid())
        out=base/session;out.mkdir()
        commit=subprocess.check_output(['git','-C',str(HERE),'rev-parse','HEAD'],text=True).strip()
        summary=dict(schema=1,session=session,task_commit=commit,status='STARTING',training=True,promoted=False,batches=[],candidates={},seed_set='champion040')
        dump(out/'summary.json',summary)
        def publish(path,name):
            pub.PREFIX='research/castle/champion040'
            c=pub.publish(HERE, f'{pub.PREFIX}/{session}/{name}.json',path.read_bytes())
            print('CHAMPION_PUBLISHED',name,c,flush=True)
        def stop():
            return (base/'STOP').exists()
        try:
            with E.exclusive(state/'night.lock'):
                check((state/'STOP').exists(),'old selfplay must remain stopped')
                meta=W.latest(state)
                check(meta['generation']==31,'expected frozen G0031 corpus, inspect latest')
                check((state/'next-seed.json').is_file(),'missing original seed cursor')
                summary['original_corpus']={t:meta['teams'][t]['corpus_sha256'] for t in W.TEAMS}
                corpora={t:W.corpus(state,meta,t) for t in W.TEAMS}
                parents=out/'parent'
                hashes={}
                for team,(n,sha) in PARENTS.items():
                    src=W.generation_weights(state,n,team)
                    dst=parents/team/'weights.json';dst.parent.mkdir(parents=True)
                    check(W.T.digest(src)==sha,'parent identity')
                    shutil.copy2(src,dst);check(W.T.digest(dst)==sha,'parent copy')
                    hashes[team]=sha
                summary.update(status='COLLECTING',parent_sha256=hashes)
                dump(out/'summary.json',summary)
                for i in range(a.batches):
                    if stop():
                        summary['status']='STOP_REQUESTED';return 0
                    check(shutil.disk_usage(base).free>=100*GIB,'disk reserve')
                    seed=reserve(state) # same global selfplay allocator; prevent reuse
                    run_id=f'{session}-{seed}'
                    batch=base/'collection'/f'CASTLE-008-{run_id}'
                    item=dict(seed=seed,status='RUNNING',path=str(batch))
                    summary['batches'].append(item);dump(out/'summary.json',summary)
                    print('CHAMPION_BATCH_BEGIN',i+1,'/',a.batches,seed,flush=True)
                    subprocess.run([sys.executable,'-u',str(HERE.parent/'035-castle/castle_pilot040.py'),
                        '--root',str(root),'--first-seed',str(seed),'--run-id',run_id,
                        '--model-a',str(parents/'A/weights.json'),'--model-b',str(parents/'B/weights.json')],check=True)
                    raw=json.loads((batch/'report.json').read_text())
                    r=accepted_report(raw,batch,seed)
                    metrics=validate(r,seed,commit,set(r['accepted_seeds']))
                    check(r['model_sha256']==hashes and raw['qwen']=={'status':'OFF','plans':[],'reason':'CHAMPION040 controlled experiment'},'collection identity')
                    x,y,g,owners,analysis=read_batch(batch,r,neural=True)
                    corpora={t:append_experience(corpora[t],x,y,g,owners,t) for t in W.TEAMS}
                    sha=archive(batch,out/f'batch-{seed}.tar.gz',r)
                    item.update(status='ACCEPTED',metrics=metrics,accepted_seeds=r['accepted_seeds'],excluded_seeds=r['excluded_seeds'],
                        archive_sha256=sha,competition=batch_score(r),analysis=analysis,new_examples={t:int((owners==t).sum()) for t in W.TEAMS},
                        corpus_examples={t:len(corpora[t][0]) for t in W.TEAMS})
                    dump(out/'summary.json',summary)
                    report=out/f'batch-{seed}.json';dump(report,item);publish(report,f'batch-{seed}')
                    for s in r['accepted_seeds']:
                        lane=batch/f'seed-{s}';slot=lane/'private-data'
                        check(slot.is_dir() and not slot.is_symlink() and slot.resolve().parent==lane.resolve() and lane.resolve().parent==batch.resolve(),'unsafe slot')
                        shutil.rmtree(slot)
                    print('CHAMPION_BATCH_ACCEPTED',i+1,'/',a.batches,metrics,flush=True)
                if stop():summary['status']='STOP_REQUESTED';return 0
                summary['status']='TRAINING'
                for j,t in enumerate(W.TEAMS):
                    x,y,g=corpora[t]
                    dest=out/'corpus'/t;dest.mkdir(parents=True)
                    cp=dest/'experience.npz';np.savez_compressed(cp,x=x,y=y,groups=g)
                    info=dict(examples=len(x),corpus_sha256=W.T.digest(cp),variants={})
                    init=W.T.load(parents/t/'weights.json')
                    for name,initial,epochs,lr in [('warm',init,6,.0004),('cold',None,24,.002)]:
                        dst=out/name/t/'weights.json';dst.parent.mkdir(parents=True)
                        seed=640040+100000*j
                        models=W.train_from(x,y,g,seed,initial,epochs,lr)
                        W.T.save(dst,models)
                        check(np.array_equal(W.T.forecasts(x[:128],models),W.T.forecasts(x[:128],W.T.load(dst))),'prediction roundtrip')
                        check(W.T.digest(dst)!=hashes[t],'unchanged candidate')
                        info['variants'][name]=dict(model_sha256=W.T.digest(dst),seed=seed,epochs=epochs,lr=lr)
                        print('CHAMPION_TRAINED',name,t,len(x),flush=True)
                    summary['candidates'][t]=info
                check(W.latest(state)==meta,'original checkpoint changed')
                summary['status']='EXAM_READY';dump(out/'summary.json',summary)
                evidence=out/'training.json';dump(evidence,summary);publish(evidence,'training')
            if stop():summary['status']='STOP_REQUESTED';return 0
            name='c040-'+session
            args=[sys.executable,'-u',str(HERE/'exam040.py'),'--root',str(root),'--run',name,
                  '--set','champion040','--seeds','16','--workers','8']
            for candidate in ('parent','warm','cold'):
                args+=['--candidate',f'{candidate}=dir:{out/candidate}']
            print('CHAMPION_EXAM_BEGIN',name,flush=True)
            summary.update(status='EXAM_RUNNING',exam_run=name);dump(out/'summary.json',summary)
            subprocess.run(args,check=True)
            report=W.out_dir(root)/f'champion040-{name}'/'report.json'
            z=json.loads(report.read_text())
            check(len(z['battles'])==576 and not z['initial_mismatch_seeds'],'exam integrity')
            for t in W.TEAMS:
                check(z['weights_sha256'][f'parent/{t}']==hashes[t],'parent exam identity')
                for k,v in summary['candidates'][t]['variants'].items():
                    check(z['weights_sha256'][f'{k}/{t}']==v['model_sha256'],'candidate exam identity')
            publish(report,'exam')
            summary.update(status='COMPLETE',exam=str(report),exam_sha256=W.T.digest(report),primary=z['primary_comparisons'])
            print('CHAMPION_COMPLETE',out,'no promotion',flush=True)
        except BaseException as ex:
            summary.update(status='FAILED',error=repr(ex));raise
        finally:
            dump(out/'summary.json',summary)
        return 0
if __name__=='__main__':raise SystemExit(main())
