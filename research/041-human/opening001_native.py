#!/usr/bin/env python3
"""Capture fresh native opening snapshots; compare observations with Gym, never translate IDs blindly."""
import argparse,importlib.util,json,os,sys,time
from pathlib import Path
from import_human041 import atomic,encoded,digest,need,NAMES
from prepare_roots_r1b import sha,load
from capture_search import snapshot
import search046_worker as D
from reuse_r1b import clear_env

ENGINE={'libvcmi.so':'55513e0efd944fbe789ada6eb86a8011422e2d1c7aae4f56a1670bc6ef4746ae',
        'vcmiclient':'437d2383d73c4cc489160eecb7a0c5a4667401a981e59daf00e78a5a21aeae6e',
        'vcmiserver':'efac8ae9025889ede5c0ec48baee423808c5a4c683f5894d1b0b26e1c681aced'}
B='d566d42c45f0e55c05ce89814dfb33941abb4bbc1ca1f091c639200728ad6d1e'
def main():
    p=argparse.ArgumentParser()
    for k in ('runtime','weights','out','roots'):p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--step',type=int,choices=(1,2),required=True);a=p.parse_args()
    clear_env()
    for key in ('CASTLE_RESEED','CASTLE_RESEED_TURN','CASTLE_RESEED_REQUEST','VCMI_INTERACTIVE049_DIR','VCMI_CHECKPOINT049_DIR'):
        os.environ.pop(key,None)
    need({k:sha(a.runtime/'bin'/k) for k in ENGINE}==ENGINE,'R1C engine hashes')
    need(sha(a.weights)==B,'TACTIC002 B pin')
    out=a.out;need(out.is_dir(),'private lane')
    rt=a.runtime;binary=rt/'bin'
    os.environ['LD_LIBRARY_PATH']=str(binary)+':'+str(rt/'compat/onnxruntime')
    sys.path.insert(0,str(rt/'native-docs/research/039-native'))
    import play_native039 as P
    model=P.load(a.weights)
    td=rt/'trainer021';sys.path.insert(0,str(td))
    trspec=importlib.util.spec_from_file_location('trainer021_original',td/'trainer.py')
    trainer=importlib.util.module_from_spec(trspec);trspec.loader.exec_module(trainer)
    trainer.sp=D.Headless();trainer.PROFILE=rt/'profile';trainer.check(td/'cases/B13')
    bridge=out/'bridge';bridge.mkdir()
    for s in (0,1):(bridge/f'side-{s}').mkdir()
    snap=out/'snapshots';snap.mkdir();bp=out/'battle'
    os.environ.update(VCMI_CASTLE_NATIVE=str(bridge),VCMI_CASTLE_DUAL='1',
        VCMI_CHECKPOINT_SEARCH_DIR=str(snap),VCMI_CHECKPOINT_SEARCH_STEP=str(a.step))
    roots=load(a.roots);records=[];sent=[];serial=[1,1];proc=None
    report=dict(status='FAILED',step=a.step,engine=ENGINE,model_sha256=B,restored=False,scope='fresh native capture and shadow action; not full cold restore')
    try:
        proc=trainer.start('B13','MMAI',bp,cases=td/'cases',b=binary)
        deadline=time.monotonic()+120
        while len(sent)<a.step:
            need(proc.poll() is None and time.monotonic()<deadline,'native request timeout')
            raw,lines=D.check_actions(bp,bridge,sent)
            if len(lines)<len(sent):time.sleep(.02);continue
            ready=[s for s in (0,1) if (bridge/f'side-{s}'/f'request-{serial[s]}.json').is_file()]
            if not ready:time.sleep(.02);continue
            need(len(ready)==1,'native concurrent requests')
            s=ready[0];n=serial[s];folder=bridge/f'side-{s}'
            payload=(folder/f'request-{n}.json').read_bytes();q=json.loads(payload)
            need(q['side']==s and q['serial']==n,'native request identity')
            text=(folder/f'render-{n}.txt').read_text()
            canonical=P.normalize(json.dumps(q['graph'],allow_nan=False).encode())
            graph=json.loads(canonical)
            row=dict(side=s,round=q['round'],values=q['values'],legal_ids=graph['active_action_ids'],
                     action_types=q['action_types'],slots={k:P.cells(text,k) for k in P.ROWS})
            facts=P.scene(graph,row,P.board_rows(text),P.NAMES,set(row['legal_ids']))
            hist=P.previous(raw.decode(),q['creature_values'],q['start_total'])
            need(len(hist)==len(sent),'native prefix history')
            z=P.forecasts(P.matrix(graph,row),model);aid=int(P.greedy(row,hist,z,P.tactics(graph,row)))
            need(aid in row['legal_ids'],'native chosen legal')
            h=digest(canonical)
            rec=dict(step=len(sent)+1,side=s,serial=n,round=q['round'],actor=facts['actor'],action=aid,
                     action_semantics=facts['actions'][str(aid)],canonical_sha256=h,request_sha256=digest(payload),legal_ids=row['legal_ids'],values=row['values'],
                     gym_matches=[r['id'] for r in roots if r['root']==h and r['side']==s and r['turn']==len(sent)+1])
            records.append(rec)
            if len(sent)+1==a.step:
                (out/'root-request.json').write_bytes(payload)
                (out/'root-render.txt').write_text(text)
                (out/'prefix-actions.txt').write_bytes(raw)
                atomic(out/'root-decision.json',encoded(rec))
            atomic(folder/f'reply-{n}.txt',(str(aid)+'\n').encode());sent.append((s,n,aid));serial[s]+=1
        marker=snap/str(a.step)/'accepted.txt'
        deadline=time.monotonic()+90
        while not marker.is_file():
            need(proc.poll() is None and time.monotonic()<deadline,'native snapshot receipt timeout')
            time.sleep(.02)
        proof=snapshot(out,a.step)
        # Match the accepted engine action, not merely the requested action.
        deadline=time.monotonic()+30
        while True:
            raw,lines=D.check_actions(bp,bridge,sent)
            if len(lines)==len(sent):break
            need(proc.poll() is None and time.monotonic()<deadline,'native acceptance timeout')
            time.sleep(.02)
        report.update(status='NATIVE_CAPTURE_PASS',records=records,proof=proof,
                      actual_actions=len(lines),snapshot=str(snap/str(a.step)),
                      matches=records[-1]['gym_matches'])
        print('OPENING_NATIVE_CAPTURE_PASS',a.step,'actor',records[-1]['actor'],'gym matches',report['matches'],flush=True)
    except BaseException as e:report.update(error=repr(e),records=records);raise
    finally:
        if proc is not None:D.stop_group(proc)
        atomic(out/'native-result.json',encoded(report))
if __name__=='__main__':main()
