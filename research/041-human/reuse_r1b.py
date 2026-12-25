#!/usr/bin/env python3
"""R1B.6: paired warm replay vs reusable cold checkpoint, two repeats per root."""
import argparse,concurrent.futures,importlib.util,json,os,statistics,subprocess,sys,time
from pathlib import Path
from types import SimpleNamespace
import auto_r1b_multi as A
import search051 as S
import suffix_r1b as F
from import_human041 import atomic,encoded,digest,need,read_archive
from prepare_roots_r1b import ROOTS,sha,load

APPROVED='8cf35853acf20ef3fc46145f0516eda67250c789f4fb57e2d755a2d833f44099'
SESSION='20261225-190346-262029'
def inputs(a):
    src=a.roots/f'root-{a.id}';m=load(src/'manifest.json')
    spec=load(src/'job.json')
    oldslot=Path(m['source_slot']);receipt=load(oldslot/'receipt.json')
    need(S.signature(receipt)==spec['expected'],'reference receipt')
    native=Path(receipt['run']).resolve()
    need(native.is_relative_to(oldslot.resolve()),'reference path')
    reference=[json.loads(l) for l in (native/'decisions.jsonl').read_text().splitlines()]
    need(digest(encoded(reference))==receipt['decision_sha256'] and len(reference)==receipt['decisions'],'reference sequence')
    saved=a.approved/f'root-{a.id}/capture/root-{a.id}/proof'
    row=next(z for z in load(a.approved/'report.json')['roots'] if z['root']==a.id)
    histories=[A.history(saved/f'state-{s}.txt',s,m['prefix_side_actions'][s]) for s in (0,1)]
    need(histories==row['history'],'approved both-side histories')
    need(row['status']=='R1B_AUTONOMOUS_PILOT_PASS' and row['decision_sha256']==digest(encoded(reference[m['step']-1:])),'approved suffix')
    return src,m,spec,reference,saved,row

def clear_env():
    for k in ('VCMI_R1B_HISTORY_DIR','VCMI_R1B_GRAPH_ROOT','VCMI_R1B_GRAPH_OUT','VCMI_R1B_GRAPH_SIDE','VCMI_R1B_GRAPH_SERIAL','VCMI_CHECKPOINT_SEARCH_DIR','VCMI_CHECKPOINT_SEARCH_STEP','VCMI_CHECKPOINT_R1B_ROOTS','VCMI_CHECKPOINT_R1B_PROOF','VCMI_CHECKPOINT_R1B_PLANS','VCMI_R1B_COLD_HISTORIES','VCMI_R1B_COLD_BRIDGE','VCMI_R1B_COLD_ROOT','VCMI_R1B_COLD_ONLY'):
        os.environ.pop(k,None)

def cold(a,src,m,spec,reference,saved,row):
    rt=a.runtime;binary=rt/'bin'
    os.environ['LD_LIBRARY_PATH']=str(binary)+':'+str(rt/'compat/onnxruntime')
    sys.path.insert(0,str(rt/'native-docs/research/039-native'))
    import play_native039 as P
    weight=rt/'weights.json';need(sha(weight)==S.D.MODEL_SHA,'model identity')
    model=P.load(weight)
    td=rt/'trainer021';sys.path.insert(0,str(td))
    trspec=importlib.util.spec_from_file_location('trainer021_original',td/'trainer.py')
    trainer=importlib.util.module_from_spec(trspec);trspec.loader.exec_module(trainer)
    trainer.sp=S.D.Headless();trainer.PROFILE=rt/'profile';trainer.check(td/'cases/B13')
    bridge=a.run/'bridge';bridge.mkdir()
    bootbridge=a.run/'bootstrap-bridge';bootbridge.mkdir()
    for b in (bridge,bootbridge):
        for side in (0,1):(b/f'side-{side}').mkdir()
    proof=a.run/'proof';proof.mkdir()
    out=proof/f'root-{a.id}';bp=a.run/'bootstrap'
    os.environ.update(VCMI_CASTLE_NATIVE=str(bootbridge),VCMI_CASTLE_DUAL='1',
        VCMI_CHECKPOINT_R1B_ROOTS=str(a.roots),VCMI_CHECKPOINT_R1B_PROOF=str(proof),
        VCMI_CHECKPOINT_R1B_PLANS=str(a.campaign/'plans'),VCMI_R1B_COLD_HISTORIES=str(saved),
        VCMI_R1B_COLD_BRIDGE=str(bridge),VCMI_R1B_COLD_ROOT=str(a.id),VCMI_R1B_COLD_ONLY='1')
    archive=Path(spec['job']['archive']);files=read_archive(archive)
    proc=None;future=None
    started=time.monotonic()
    try:
        proc=trainer.start('B13','MMAI',bp,cases=td/'cases',b=binary)
        first=reference[0];side=first['side'];folder=bootbridge/f'side-{side}'
        req=folder/'request-1.json';deadline=time.monotonic()+90
        while not req.is_file():
            need(proc.poll() is None and time.monotonic()<deadline,'bootstrap first request')
            time.sleep(.02)
        payload=req.read_bytes();q=json.loads(payload)
        need(digest(payload)==first['request_sha256'] and q['side']==side and q['serial']==1,'bootstrap first graph')
        need((bp/'castle-initial.txt').read_bytes()==files['battle/castle-initial.txt'],'bootstrap initial proof')
        need(first['chosen'] in q['graph']['active_action_ids'],'bootstrap trigger legality')
        need(not S.D.read_log(bp)[1],'bootstrap already executed action')
        # Reply only to trigger the server's pre-action checkpoint hook.
        atomic(folder/'reply-1.txt',(str(first['chosen'])+'\n').encode())
        A.ID=a.id
        marker=out/'cold-only-complete.txt'
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            future=pool.submit(A.controller,a,src,a.run,bridge,proof,P,P.greedy,model,reference)
            try:
                deadline=time.monotonic()+1250
                while not future.done():
                    if proc.poll() is not None and not marker.exists():raise ValueError('bootstrap exited without cold receipt')
                    need(time.monotonic()<deadline,'cold timeout')
                    time.sleep(.02)
                count=future.result()
                while not marker.is_file():
                    need(proc.poll() is None and time.monotonic()<deadline,'missing cold-only receipt')
                    time.sleep(.02)
            except BaseException:
                for s in (0,1):(bridge/f'side-{s}'/'ERROR').write_text('cold-only cancelled')
                raise
        need(marker.read_text()=='R1B_COLD_ONLY_COMPLETE bootstrap_actions=0\n','intentional exit receipt')
    finally:
        if proc is not None:S.D.stop_group(proc)
    engine_elapsed=time.monotonic()-started
    need(not S.D.read_log(bp)[1],'bootstrap executed action')
    need((out/'isolation.txt').read_text()=='R1B_ORIGINAL_UNCHANGED prefix_executed=0\n','isolation')
    for k in ('battle.bin','units.bin','randomizer.bin'):
        need(sha(out/k)==m['files'][k]['sha256'],'initial snapshot '+k)
    result=F.verify_suffix(SimpleNamespace(run=a.campaign),f'root-{a.id}',out)
    records=[json.loads(l) for l in (a.run/'cold-decisions.jsonl').read_text().splitlines()]
    need(records==reference[m['step']-1:] and count==row['suffix_actions']==result['suffix_actions'],'cold suffix sequence')
    need(digest(encoded(records))==row['decision_sha256'],'cold approved digest')
    # Reference hashes, full suffix trace and original terminal proof must all match.
    return dict(status='PASS',root=a.id,mode='cold',executed=count,bootstrap_actions=0,
        prefix_omitted=m['step']-1,decision_sha256=row['decision_sha256'],terminal=result['terminal'],engine_seconds=engine_elapsed)

def worker(a):
    clear_env()
    src,m,spec,reference,saved,row=inputs(a)
    if a.mode=='warm':
        job=a.run/'job.json';atomic(job,encoded(spec['job']))
        start=time.monotonic()
        S.worker(SimpleNamespace(root=a.root,runtime=a.runtime,slot=a.run,job=job,action=spec['action']))
        elapsed=time.monotonic()-start
        z=load(a.run/'receipt.json')
        need(S.signature(z)==spec['expected'],'warm reference signature')
        result=dict(status='PASS',root=a.id,mode='warm',executed=z['decisions'],bootstrap_actions=0,
                    prefix_omitted=0,decision_sha256=z['decision_sha256'],terminal=z['terminal'],engine_seconds=elapsed)
    else:result=cold(a,src,m,spec,reference,saved,row)
    need(result['terminal']==row['terminal'],'terminal parity')
    atomic(a.run/'result.json',encoded(result))
    print('R1B_REUSE_CASE_PASS',a.id,a.mode,result['executed'],result['engine_seconds'],flush=True)

def main():
    p=argparse.ArgumentParser()
    for k in ('root','runtime','roots','run'):p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--campaign',type=Path);p.add_argument('--approved',type=Path)
    p.add_argument('--id',type=int,choices=list(ROOTS));p.add_argument('--mode',choices=('warm','cold'));p.add_argument('--worker',action='store_true');a=p.parse_args()
    if a.worker:worker(a);return
    a.approved=a.root/'castle-checkpoint-search-r1b-multi'/SESSION
    need(sha(a.approved/'report.json')==APPROVED,'approved R1B.5 report')
    approved=load(a.approved/'report.json')
    need(approved['status']=='R1B_AUTONOMOUS_MULTI_PASS' and {z['root'] for z in approved['roots']}==set(ROOTS),'approved coverage')
    need(sha(a.roots/'report.json')==A.G.REPORT,'approved package report')
    for m in load(a.roots/'report.json')['roots']:
        for k,v in m['files'].items():need(sha(a.roots/f"root-{m['root']}"/k)==v['sha256'],'root file pin')
    a.run.mkdir(parents=True,exist_ok=False)
    report=dict(status='FAILED_OR_INTERRUPTED',rows=[],training_labels=0,approved=APPROVED)
    try:
        F.prepare(a)
        for id in (48,39,24,7,0):
            for rep in (1,2):
                for mode in (('warm','cold') if rep==1 else ('cold','warm')):
                    lane=a.run/f'root-{id}-{rep}-{mode}';lane.mkdir()
                    cmd=['bwrap','--die-with-parent','--unshare-pid','--unshare-net','--ro-bind','/','/','--dev','/dev','--proc','/proc','--tmpfs','/tmp','--bind',str(lane),str(lane),'--',sys.executable,'-u',str(Path(__file__).resolve()),'--worker','--id',str(id),'--mode',mode]
                    for k in ('root','runtime','roots','approved'):cmd+=['--'+k,str(getattr(a,k))]
                    cmd+=['--run',str(lane),'--campaign',str(a.run)]
                    start=time.monotonic()
                    subprocess.run(cmd,check=True,timeout=1950)
                    z=load(lane/'result.json')
                    need(z['status']=='PASS' and z['root']==id and z['mode']==mode,'case receipt')
                    report['rows'].append(dict(z,repeat=rep,wall_seconds=time.monotonic()-start))
                    atomic(a.run/'report.json',encoded(report))
                    print('R1B_REUSE_PROGRESS',len(report['rows']),'/20',flush=True)
        need(len(report['rows'])==20,'complete cases')
        warm=[z for z in report['rows'] if z['mode']=='warm'];cold=[z for z in report['rows'] if z['mode']=='cold']
        need(sum(z['executed'] for z in warm)==1166 and sum(z['executed'] for z in cold)==914 and sum(z['prefix_omitted'] for z in cold)==252,'execution counts')
        need(all(z['bootstrap_actions']==0 for z in cold),'bootstrap execution')
        report['warm_wall_seconds']=sum(z['wall_seconds'] for z in warm)
        report['cold_wall_seconds']=sum(z['wall_seconds'] for z in cold)
        report['speedup']=report['warm_wall_seconds']/report['cold_wall_seconds']
        report['status']='R1B_REUSE_BENCH_PASS'
    except BaseException as e:report['error']=repr(e);raise
    finally:
        atomic(a.run/'report.json',encoded(report));print('R1B_REUSE_SUMMARY',a.run/'report.json',report['status'],flush=True)
if __name__=='__main__':main()
