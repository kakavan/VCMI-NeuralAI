#!/usr/bin/env python3
"""R1B.7: reuse the same checkpoint for three root actions, two cold repeats.
Compare to pinned R1A/SEARCH051 full-replay reference; no model training or reseed.
"""
import argparse,concurrent.futures,importlib.util,json,os,shutil,subprocess,sys,time
from pathlib import Path
from types import SimpleNamespace
import auto_r1b_multi as A
import reuse_r1b as R
import search051 as S
import suffix_r1b as F
import continuation051 as C
from native_replay042 import events
from import_human041 import atomic,encoded,digest,need,read_archive
from prepare_roots_r1b import ROOTS,sha,load

BENCH='807f091e4a3f6d13fc2357d4dc1200efc6193bf61d164cce17fe03c0ffe3b4b0'
R1A='da4781261876760f4fa4357be39adf0485a7a4da3d8a7b3e2face5e056e29c03'
ENGINE={'vcmiclient':'b2431edceb0c9e8befc3af3ce45e03e1adda360ffa9885098a0134d8ebfb57bb',
        'vcmiserver':'fd0567c8a929f4ea5622da3146bf9ad0ee6293a1412fbe3b7c795bfcea728c51',
        'libvcmi.so':'65bcee2cfc95baccea8c70c1bce1244dc1f0fdfd4d290313f46f50a8b62b7e75'}

def old_report(root):
    base=root/'castle-checkpoint-search-r1a/20261224-234626-28303'
    need(sha(base/'report.json')==R1A,'approved R1A report')
    report=load(base/'report.json')
    need(report['status']=='CHECKPOINT_SEARCH_R1A_PASS' and len(report['rows'])==30,'R1A coverage')
    return base,report

def schedule(report):
    result=[]
    for root,step in ROOTS.items():
        rows=[z for z in report['rows'] if z['root']==root]
        need(len(rows)==6 and all(z['step']==step for z in rows),'root coverage')
        actions=sorted({z['action'] for z in rows})
        need(len(actions)==3,'action coverage')
        for action in actions:
            pair=sorted((z for z in rows if z['action']==action),key=lambda z:z['repeat'])
            need([z['repeat'] for z in pair]==[1,2],'reference repeats')
            need(pair[0]['signature']==pair[1]['signature'] and pair[0]['snapshot']==pair[1]['snapshot'],'reference repeat mismatch')
            for rep in (1,2):result.append((root,action,rep))
    need(len(result)==30 and len(set(result))==30,'schedule coverage')
    return result

def alternative(a):
    src,m,original,baseline,saved,oldrow=R.inputs(a)
    base,report=old_report(a.root)
    pair=[z for z in report['rows'] if z['root']==a.id and z['action']==a.action]
    need(len(pair)==2,'alternative coverage')
    approved=next(z for z in pair if z['repeat']==1)
    for k in ('world.bin','battle.bin','units.bin','randomizer.bin','derived.txt','units.txt'):
        need(approved['snapshot']['root'][k]==m['files'][k]['sha256'],'alternative root state '+k)
    slot=base/f'r{a.id}-a{a.action}-rep1'
    spec=load(slot/'job.json');r=load(slot/'receipt.json')
    need(spec['job']==original['job'] and spec['action']==a.action and spec['root']==a.id,'alternative job identity')
    need(S.signature(r)==spec['expected']==approved['signature'],'alternative reference signature')
    S.verify(r,spec['job'],a.action)
    native=Path(r['run']).resolve()
    need(native.is_relative_to(slot.resolve()),'reference path')
    reference=[json.loads(l) for l in (native/'decisions.jsonl').read_text().splitlines()]
    need(len(reference)==r['decisions'] and digest(encoded(reference))==r['decision_sha256'],'reference decisions')
    start=m['step']-1
    need(reference[:start]==baseline[:start],'alternative historical decisions')
    need(reference[start]['request_sha256']==m['root_request_sha256'] and reference[start]['chosen']==a.action,'alternative root request')
    need(a.action in load(src/'root-request.json')['graph']['active_action_ids'],'alternative legality')
    raw=(native/'battle/actions.txt').read_bytes();lines=events(raw)
    accepted=[l.split(' | ')[0] for l in lines if l.startswith('ACTION ')]
    need(len(accepted)==len(reference) and digest(encoded(accepted))==r['action_sha256'],'reference actions')
    indices=[i for i,l in enumerate(lines) if l.startswith('ACTION ')]
    prefix=events((src/'prefix-actions.txt').read_bytes())
    need([l for l in prefix if l.startswith(('ACTION ','HIT '))]==[l for l in lines[:indices[start]] if l.startswith(('ACTION ','HIT '))],'alternative historical events')
    suffix=[l for l in lines[indices[start]:] if l.startswith(('ACTION ','HIT '))]
    a.campaign=a.run
    plan=a.run/'plans'/f'root-{a.id}';plan.mkdir(parents=True)
    (plan/'expected-actions.txt').write_text('\n'.join(suffix)+'\n')
    (plan/'expected-terminal.txt').write_bytes((native/'battle/castle-terminal.txt').read_bytes())
    expected={'suffix':len(reference)-start,'terminal':r['terminal'],
              'root_post':{k:approved['snapshot']['post'][k]['sha256'] for k in ('battle','units','randomizer')},
              'reference_signature':S.signature(r)}
    atomic(plan/'expected.json',encoded(expected))
    row={'suffix_actions':expected['suffix'],'decision_sha256':digest(encoded(reference[start:]))}
    return src,m,spec,reference,saved,row,expected

def controller(a,src,slot,bridge,proof,P,original,model,reference):
    prefix=(src/'prefix-actions.txt').read_text()
    m=load(src/'manifest.json')
    serial=m['next_serial'][:]
    start=m['step']-1
    deadline=time.monotonic()+1200
    trace=slot/'cold-decisions.jsonl'
    suffix=proof/f'root-{a.id}'/'suffix-actions.txt'
    values=None
    try:
        for index in range(start,len(reference)):
            # Discover actual next request, not the expected side.
            while True:
                ready=[s for s in (0,1) if (bridge/f'side-{s}'/f'request-{serial[s]}.json').is_file()]
                if ready:break
                need(not any((bridge/f'side-{s}'/'ERROR').exists() for s in (0,1)),'cold cancelled')
                need(time.monotonic()<deadline,'cold request timeout')
                time.sleep(.02)
            need(len(ready)==1,'simultaneous cold requests')
            s=ready[0];n=serial[s];folder=bridge/f'side-{s}'
            payload=(folder/f'request-{n}.json').read_bytes();q=json.loads(payload)
            old=reference[index]
            need(q['side']==s==old['side'] and q['serial']==n==old['serial'],'cold request identity')
            need(digest(payload)==old['request_sha256'],f'cold graph mismatch step {index+1}')
            text=(folder/f'render-{n}.txt').read_text()
            graph=json.loads(P.normalize(json.dumps(q['graph'],allow_nan=False).encode()))
            row=dict(side=s,round=q['round'],values=q['values'],legal_ids=graph['active_action_ids'],
                     action_types=q['action_types'],slots={k:P.cells(text,k) for k in P.ROWS})
            facts=P.scene(graph,row,P.board_rows(text),P.NAMES,set(row['legal_ids']))
            need(facts['actor']==old['actor'] and q['round']==old['round'],'cold actor/round')
            counts=[[int(v or 0) for v in x[:7]] for x in row['slots']['Qty']]
            vals=q['creature_values'];total=q['start_total']
            need(row['values']==[1000*sum(c*v for c,v in zip(x,vals))//total for x in counts],'cold quantities')
            raw=prefix+(suffix.read_text() if suffix.is_file() else '')
            hist=P.previous(raw,vals,total)
            need(len(hist)==index,'cold executed history length')
            x=P.matrix(graph,row);need(x.shape[1]==901,'cold feature width')
            if index==start:aid=a.action
            else:aid=C.choose(original,row,hist,P.forecasts(x,model),P.tactics(graph,row))
            need(aid in row['legal_ids'] and aid==old['chosen'],f'cold policy mismatch step {index+1}')
            need(facts['actions'][str(aid)]==old['action'],'cold mapped action')
            record=dict(step=index+1,side=s,serial=n,chosen=aid,request_sha256=digest(payload),actor=facts['actor'],action=facts['actions'][str(aid)],round=q['round'],values=q['values'])
            need(record==old,'cold decision record')
            with trace.open('ab') as f:f.write(encoded(record)+b'\n')
            atomic(folder/f'reply-{n}.txt',(str(aid)+'\n').encode())
            serial[s]+=1
            print('R1B_AUTONOMOUS_MATCH',index+1,'/',len(reference),flush=True)
        return len(reference)-start
    except BaseException as e:
        for s in (0,1):(bridge/f'side-{s}'/'ERROR').write_text(repr(e))
        raise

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
            future=pool.submit(controller,a,src,a.run,bridge,proof,P,P.greedy,model,reference)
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
    return dict(status='PASS',root=a.id,action=a.action,mode='cold',executed=count,bootstrap_actions=0,
        prefix_omitted=m['step']-1,decision_sha256=row['decision_sha256'],terminal=result['terminal'],engine_seconds=engine_elapsed)


def worker(a):
    R.clear_env()
    src,m,spec,reference,saved,row,expected=alternative(a)
    result=cold(a,src,m,spec,reference,saved,row)
    need(result['terminal']==expected['terminal'],'alternative terminal parity')
    atomic(a.run/'result.json',encoded(result))
    print('R1B_ALT_CASE_PASS',a.id,a.action,result['executed'],flush=True)

def main():
    p=argparse.ArgumentParser()
    for k in ('root','runtime','roots','run'):p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--approved',type=Path);p.add_argument('--id',type=int,choices=list(ROOTS))
    p.add_argument('--action',type=int);p.add_argument('--workers',type=int,default=4);p.add_argument('--worker',action='store_true');a=p.parse_args()
    if a.worker:worker(a);return
    need(1<=a.workers<=4,'worker range')
    for k,v in ENGINE.items():need(sha(a.runtime/'bin'/k)==v,'frozen engine '+k)
    bench=a.root/'castle-checkpoint-search-r1b-reuse/20261225-192201-266036/report.json'
    need(sha(bench)==BENCH and load(bench)['status']=='R1B_REUSE_BENCH_PASS','approved reuse benchmark')
    a.approved=a.root/'castle-checkpoint-search-r1b-multi'/R.SESSION
    need(sha(a.approved/'report.json')==R.APPROVED,'approved portable histories')
    need(sha(a.roots/'report.json')==A.G.REPORT,'approved package report')
    for m in load(a.roots/'report.json')['roots']:
        for k,v in m['files'].items():need(sha(a.roots/f"root-{m['root']}"/k)==v['sha256'],'root file pin')
    _,old=old_report(a.root);work=schedule(old)
    a.run.mkdir(parents=True,exist_ok=False)
    report=dict(status='FAILED_OR_INTERRUPTED',rows=[],planned=len(work),training_labels=0,
                benchmark_sha256=BENCH,reference_sha256=R1A,engine_sha256=ENGINE)
    def save():atomic(a.run/'report.json',encoded(report))
    def launch(job):
        root,action,rep=job;lane=a.run/f'root-{root}-a{action}-rep{rep}';lane.mkdir()
        cmd=['bwrap','--die-with-parent','--unshare-pid','--unshare-net','--ro-bind','/','/','--dev','/dev','--proc','/proc','--tmpfs','/tmp','--bind',str(lane),str(lane),'--',sys.executable,'-u',str(Path(__file__).resolve()),'--worker','--id',str(root),'--action',str(action)]
        for k in ('root','runtime','roots','approved'):cmd+=['--'+k,str(getattr(a,k))]
        cmd+=['--run',str(lane)]
        start=time.monotonic()
        with (lane/'worker.log').open('wb') as log:
            proc=subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,timeout=1950)
        need(proc.returncode==0,'alternative worker failed '+str(lane))
        z=load(lane/'result.json')
        need((z['root'],z['action'],z['status'],z['bootstrap_actions'])==(root,action,'PASS',0),'case receipt')
        return dict(z,repeat=rep,wall_seconds=time.monotonic()-start)
    try:
        for k in ('OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS'):os.environ[k]='1'
        start=time.monotonic()
        for off in range(0,len(work),a.workers):
            need(shutil.disk_usage(a.run).free>=100*1024**3,'disk reserve')
            avail=int(next(x.split()[1] for x in Path('/proc/meminfo').read_text().splitlines() if x.startswith('MemAvailable:')))
            need(avail>=16*1024**2,'RAM reserve')
            need(not (a.run.parent/'STOP').exists(),'STOP requested')
            with concurrent.futures.ThreadPoolExecutor(max_workers=a.workers) as pool:
                failures=[]
                for f in concurrent.futures.as_completed([pool.submit(launch,j) for j in work[off:off+a.workers]]):
                    try:z=f.result()
                    except Exception as e:failures.append(repr(e));continue
                    report['rows'].append(z);save()
                    n=len(report['rows']);elapsed=time.monotonic()-start
                    print('R1B_ALT_PROGRESS',n,'/30',z['root'],z['action'],'ETA_s',round(elapsed/n*(30-n),1),flush=True)
                need(not failures,'; '.join(failures))
        need(len(report['rows'])==30,'complete alternative cases')
        for root,action,rep in work:
            if rep!=1:continue
            pair=[z for z in report['rows'] if z['root']==root and z['action']==action]
            need(len(pair)==2 and all(pair[0][k]==pair[1][k] for k in ('executed','decision_sha256','terminal','prefix_omitted')),'cold repeat mismatch')
        report['status']='R1B_ALTERNATIVE_REUSE_PASS'
        report['executed']=sum(z['executed'] for z in report['rows'])
        report['prefix_omitted']=sum(z['prefix_omitted'] for z in report['rows'])
        report['wall_seconds']=time.monotonic()-start
    except BaseException as e:report['error']=repr(e);raise
    finally:
        save();print('R1B_ALT_SUMMARY',a.run/'report.json',report['status'],flush=True)
if __name__=='__main__':main()
