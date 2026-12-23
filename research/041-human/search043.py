#!/usr/bin/env python3
"""SEARCH043 R1: exhaustive deterministic screen at one validated human root."""
import argparse
from collections import Counter
import fcntl
import importlib.util
import json
import os
from pathlib import Path
import shutil
import sys
import time
import dual042 as D
from branch042 import setup
from import_human041 import atomic,digest,encoded,need

BINARIES={'libvcmi.so':'11732a2ee2104a4857373defb909894cf987d9754b063de145c10ada52006e59',
          'vcmiclient':'b13905d39c77d85e40a24fb658503d2ad530fb51fb3cbfcbbca8e484543b6e44',
          'vcmiserver':'75489758a52cbc701e45c758f04f9cb7d191529f877a71b30db4e5bd5fe6dddc'}
CONTROLS={
    973:('4dbc5c77c6eb46855d097466cc9f459775046c760de519dd9ebf2be487b8954c','b2312993b7c06607a9ac82d1e6feb1cb1ef31ba870fca775e8d70e345988b63a',21405,158),
    1040:('0794d574c6ced2c6ddbb57e2fef061b931422f23e177b0fc060d25383cf4dccf','12b6fcab79ddb39d146cdf0ae02fcd9bffe4dc45f84f24b8bbac0e024f3db599',25014,86),
    479:('3c85be83ff40e376bdc2e4f6fe606de87fc070ac25aa7ea1340111664cbdc4da','c5e3b874cfc48591ca5be71f11e498fa793f074f9559774e7254ceed6dda928d',24298,130)
}

def action_order(ids,kinds,controls,limit):
    need(ids and all(type(i) is int for i in ids) and len(ids)==len(set(ids)) and set(kinds)=={str(i) for i in ids},'legal action coverage')
    need(set(controls)==set(CONTROLS) and set(controls)<=set(ids),'control IDs')
    need(limit==0 or limit>=3,'max-actions must be zero or >=3')
    order=list(controls)+[i for i in sorted(ids) if i not in controls]
    return order[:limit] if limit else order

def verify_result(z,aid):
    need(z['status']=='TERMINAL_OBSERVED' and z['mode']==str(aid) and z['repeat']==1 and z['model_sha256']==D.MODEL_SHA and z['root_step']==2,'terminal receipt identity')
    t=z['terminal']
    if aid in CONTROLS:
        expected=CONTROLS[aid]
        need((z['decision_sha256'],z['action_sha256'],t['remaining_value'][0],z['decisions'])==expected and t['initial_value']==153665 and t['remaining_value'][1]==0 and t['winner']==0,'known control trajectory changed')

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,required=True)
    p.add_argument('--runtime',type=Path,required=True)
    p.add_argument('--archive',type=Path,required=True)
    p.add_argument('--max-actions',type=int,default=0,help='0: all legal actions; >=3: deterministic prefix of screen')
    a=p.parse_args()
    root=a.root.resolve();runtime=a.runtime.resolve();bin=runtime/'bin'
    plan,files,controls,_,_=setup(a.archive)
    raw=files['bridge/request-1.json'];q=json.loads(raw)
    ids=q['graph']['active_action_ids'];kinds=q['action_types']
    order=action_order(ids,kinds,list(controls.values()),a.max_actions)
    need(all((bin/k).is_file() and not (bin/k).is_symlink() for k in BINARIES),'private dual binaries')
    need({k:digest((bin/k).read_bytes()) for k in BINARIES}==BINARIES,'approved server engine identity')
    os.environ['LD_LIBRARY_PATH']=str(bin)+(':'+os.environ['LD_LIBRARY_PATH'] if os.environ.get('LD_LIBRARY_PATH') else '')
    sys.path.insert(0,str(runtime/'native-docs/research/039-native'))
    import play_native039 as P
    weight=runtime/'weights.json'
    need(digest(weight.read_bytes())==D.MODEL_SHA,'frozen model identity')
    model=P.load(weight)
    td=runtime/'trainer021';sys.path.insert(0,str(td))
    spec=importlib.util.spec_from_file_location('trainer021_original',td/'trainer.py')
    trainer=importlib.util.module_from_spec(spec);spec.loader.exec_module(trainer)
    trainer.sp=D.Headless();trainer.PROFILE=runtime/'profile'
    base=root/'castle-search043';base.mkdir(exist_ok=True)
    dual=root/'castle-dual042';dual.mkdir(exist_ok=True)
    need(not (base/'STOP').exists(),'SEARCH043 STOP exists')
    print('SEARCH043_PLAN',len(order),'of',len(ids),'legal actions',dict(Counter(kinds[str(i)] for i in order)),flush=True)
    with (dual/'campaign.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        trainer.check(td/'cases/B13')
        reports=[];accepted=[]
        summary=base/f'campaign-{trainer.stamp()}.json';status='FAILED_OR_INTERRUPTED'
        def save():
            ranked=sorted(accepted,key=lambda z:(-z['terminal']['loss_pct'][0],z['terminal']['loss_pct'][1],z['root_action']))
            atomic(summary,encoded(dict(schema=1,status=status,battle_id=plan['battle_id'],root_step=2,root_request_sha256=digest(raw),model_sha256=D.MODEL_SHA,binary_sha256=BINARIES,legal_count=len(ids),planned=order,action_types=kinds,completed=len(accepted),training_labels=0,full_state_verified=False,ranked_actions=[dict(action=z['root_action'],type=kinds[str(z['root_action'])],enemy_loss_pct=z['terminal']['loss_pct'][0],own_loss_pct=z['terminal']['loss_pct'][1],winner=z['terminal']['winner'],run=z['run']) for z in ranked],reports=reports)))
        save()
        start=time.monotonic()
        try:
            for i,aid in enumerate(order,1):
                if (base/'STOP').exists():
                    status='STOP_REQUESTED';break
                need(shutil.disk_usage(base).free>=100*1024**3,'disk reserve')
                print('SEARCH043_BEGIN',i,'/',len(order),'action',aid,'type',kinds[str(aid)],flush=True)
                z=D.run(root,bin,trainer,P,model,plan,files,{str(aid):aid},str(aid),1,td)
                z['root_action']=aid
                reports.append(z);save()
                verify_result(z,aid)
                accepted.append(z);save()
                elapsed=time.monotonic()-start
                print('SEARCH043_PROGRESS',i,'/',len(order),'losses',z['terminal']['loss_pct'],'elapsed_s',round(elapsed,1),'eta_s',round(elapsed/i*(len(order)-i),1),flush=True)
            else:status='SCREEN_COMPLETE' if len(order)==len(ids) else 'SUBSET_COMPLETE'
        finally:
            save();print('SEARCH043_SUMMARY',summary,status,flush=True)
    return 0 if status in ('SCREEN_COMPLETE','SUBSET_COMPLETE','STOP_REQUESTED') else 1

if __name__=='__main__':raise SystemExit(main())
