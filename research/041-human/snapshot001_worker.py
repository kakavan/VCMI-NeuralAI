#!/usr/bin/env python3
"""Native snapshot portability test. All workers run in their own read-only sandbox."""
import argparse,hashlib,importlib.util,inspect,json,os,sys,time
from pathlib import Path
from types import SimpleNamespace
import reseed_r1c as R
import search046_worker as D
import auto_r1b_multi as A
from opening001_native import ENGINE,B
from capture_search import snapshot
from prepare_roots_r1b import sha,load,KEYS
from import_human041 import atomic,encoded,digest,need
from native_replay042 import events
from reuse_r1b import clear_env

COLD_BLOB='467bf715e8dd8693c072e61bb6c95069d642b1ce'
SEEDS=(960101,960102)
SNAP_KEYS=tuple(k for k in KEYS if k!='before.txt')
def save(p,obj):atomic(p,encoded(obj))
def inputs(a):
    need({k:sha(a.runtime/'bin'/k) for k in ENGINE}==ENGINE,'R1C engine pin')
    need(sha(a.weights)==B,'TACTIC002 B pin')
def clean():
    clear_env()
    for k in ('CASTLE_RESEED','CASTLE_RESEED_TURN','CASTLE_RESEED_REQUEST','VCMI_INTERACTIVE049_DIR','VCMI_CHECKPOINT049_DIR','VCMI_REPLAY042_HUMAN'):
        os.environ.pop(k,None)
def source_events(raw):
    return [l for l in events(raw) if l.startswith(('ACTION ','HIT '))]
def alternate(ids,kinds,baseline):
    # Fixed, outcome-independent legal choice: wait, move, defend, other attack.
    for kind in (0,2,1,3,4):
        pool=[i for i in ids if i!=baseline and kinds[str(i)]==kind]
        if pool:return min(pool)
    raise ValueError('no alternative')
def check_record(rec,expected,forced=False):
    for k in ('step','side','serial','request_sha256','actor','round','values'):
        need(rec[k]==expected[k],'reference mismatch '+k+' step '+str(rec['step']))
    if not forced:need(rec==expected,'reference decision mismatch')
def proof_graph(src,proof,rec,counts):
    for k in ('battle.bin','units.bin','randomizer.bin'):
        need(sha(proof/k)==sha(src/k),'graph restored bytes '+k)
    words=(proof/'graph-proof.txt').read_text().split()
    need(len(words)==4 and words[0]=='R1B_GRAPH_MATCH','graph match proof')
    nodes,edges,legal=map(int,words[1:]);need(min(nodes,edges,legal)>0,'empty graph')
    h=(proof/'history.txt').read_text().splitlines()
    side,serial,round,actor=map(int,h[0].split())
    eround,eactor=map(int,(src/'before.txt').read_text().splitlines()[0].split())
    need((side,serial,round,actor)==(rec['side'],rec['serial'],eround,eactor),'history identity')
    histories=[A.history(proof/f'state-{s}.txt',s,counts[s]) for s in (0,1)]
    need(histories[side][3:]==list(map(int,h[1].split())),'active history')
    commands={}
    for line in (proof/'legal-actions.txt').read_text().splitlines():
        key,value=line.split(' ',1);need(int(key) not in commands,'duplicate legal command');commands[int(key)]=value
    q=load(src/'root-request.json')
    need(list(commands)==q['graph']['active_action_ids'] and len(commands)==legal,'legal map identity')
    need(commands[rec['chosen']]==(src/'before.txt').read_text().splitlines()[1],'native action identity')
    return dict(nodes=nodes,edges=edges,legal=legal,histories=histories)

def warm(a,j):
    rt=a.runtime;binary=rt/'bin';out=a.out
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
    bp=out/'battle';snap=out/'snapshots';step=j['step']
    os.environ.update(VCMI_CASTLE_NATIVE=str(bridge),VCMI_CASTLE_DUAL='1')
    ref=load(Path(j['reference'])/'decisions.json') if j.get('reference') else None
    if j['mode']=='graph':
        need(ref is not None,'graph needs reference')
        src=Path(j['package']);proof=out/'graph-proof';proof.mkdir()
        hd=out/'histories';hd.mkdir()
        r=ref[step-1]
        os.environ.update(VCMI_R1B_GRAPH_ROOT=str(src),VCMI_R1B_GRAPH_OUT=str(proof),
            VCMI_R1B_GRAPH_SIDE=str(r['side']),VCMI_R1B_GRAPH_SERIAL=str(r['serial']),VCMI_R1B_HISTORY_DIR=str(hd))
    elif j['mode']=='replay':
        need(ref is not None,'benchmark replay needs reference')
        # Benchmark ordinary prefix replay without capture or shadow graph overhead.
    else:
        snap.mkdir();os.environ.update(VCMI_CHECKPOINT_SEARCH_DIR=str(snap),VCMI_CHECKPOINT_SEARCH_STEP=str(step))
    records=[];sent=[];serial=[1,1];proc=None;started=time.monotonic();last=started
    report=dict(status='FAILED',step=step,mode=j['mode'],first_wait=j['first_wait'],model_sha256=B,engine=ENGINE)
    try:
        proc=trainer.start('B13','MMAI',bp,cases=td/'cases',b=binary)
        while True:
            need(time.monotonic()-started<1200 and time.monotonic()-last<90,'warm timeout')
            raw,lines=D.check_actions(bp,bridge,sent)
            if proc.poll() is not None:break
            if len(lines)<len(sent):time.sleep(.02);continue
            ready=[s for s in (0,1) if (bridge/f'side-{s}'/f'request-{serial[s]}.json').is_file()]
            if not ready:time.sleep(.02);continue
            need(len(ready)==1,'simultaneous requests')
            s=ready[0];n=serial[s];folder=bridge/f'side-{s}'
            payload=(folder/f'request-{n}.json').read_bytes();q=json.loads(payload)
            need(q['side']==s and q['serial']==n,'request identity')
            text=(folder/f'render-{n}.txt').read_text()
            canonical=P.normalize(json.dumps(q['graph'],allow_nan=False).encode())
            graph=json.loads(canonical)
            row=dict(side=s,round=q['round'],values=q['values'],legal_ids=graph['active_action_ids'],
                     action_types=q['action_types'],slots={k:P.cells(text,k) for k in P.ROWS})
            need(0<=row['round']<30 and len(sent)<500,'round/action cap')
            facts=P.scene(graph,row,P.board_rows(text),P.NAMES,set(row['legal_ids']))
            counts=[[int(v or 0) for v in x[:7]] for x in row['slots']['Qty']]
            vals=q['creature_values'];total=q['start_total']
            need(row['values']==[1000*sum(c*v for c,v in zip(x,vals))//total for x in counts],'quantity/value mismatch')
            hist=P.previous(raw.decode(),vals,total);need(len(hist)==len(sent),'warm history count')
            x=P.matrix(graph,row);need(x.shape[1]==901,'feature width')
            aid=int(P.greedy(row,hist,P.forecasts(x,model),P.tactics(graph,row)))
            i=len(sent)+1
            if i==1 and j['first_wait']:
                wait=[v for v in row['legal_ids'] if row['action_types'][str(v)]==0]
                need(len(wait)==1,'initial WAIT unavailable');aid=wait[0]
            if i==1 and j.get('first_action') is not None:
                need(not j['first_wait'] and step>1,'first action override conflicts with root')
                need(digest(payload)==j['first_request_sha256'],'source first observation mismatch')
                aid=int(j['first_action'])
            if i==step and j.get('action') is not None:aid=int(j['action'])
            need(aid in row['legal_ids'],'illegal warm action')
            rec=dict(step=i,side=s,serial=n,chosen=aid,request_sha256=digest(payload),actor=facts['actor'],
                action=facts['actions'][str(aid)],round=q['round'],values=q['values'])
            if ref is not None and (j['mode'] in ('graph','replay') or i<=step):
                need(i<=len(ref),'reference length');check_record(rec,ref[i-1],j['mode']=='alternate' and i==step)
            if i==step:
                (out/'root-request.json').write_bytes(payload)
                (out/'root-render.txt').write_text(text)
                (out/'prefix-actions.txt').write_bytes(raw)
                save(out/'root-decision.json',rec)
                save(out/'root-meta.json',dict(step=step,canonical_sha256=digest(canonical),next_serial=serial[:],prefix_side_actions=[v-1 for v in serial],
                    root_side=s,root_serial=n,legal_ids=row['legal_ids'],action_types=row['action_types'],chosen=aid,actor=facts['actor']))
            records.append(rec)
            with (out/'decisions.jsonl').open('ab') as f:f.write(encoded(rec)+b'\n')
            atomic(folder/f'reply-{n}.txt',(str(aid)+'\n').encode());sent.append((s,n,aid));serial[s]+=1;last=time.monotonic()
        raw,lines=D.check_actions(bp,bridge,sent)
        need(proc.returncode==0 and len(lines)==len(sent)==len(records) and len(records)>step,'incomplete warm terminal')
        need('CASTLE_NATIVE_FAILED' not in (bp/'console.log').read_text(errors='replace'),'native failure')
        terminal=D.terminal(bp,vals)
        native=source_events(raw);indices=[i for i,l in enumerate(native) if l.startswith('ACTION ')]
        need(len(indices)==len(records),'native event coverage')
        need(source_events((out/'prefix-actions.txt').read_bytes())==native[:indices[step-1]],'prefix event boundary')
        (out/'suffix-actions.txt').write_text('\n'.join(native[indices[step-1]:])+'\n')
        (out/'terminal.txt').write_bytes((bp/'castle-terminal.txt').read_bytes())
        (out/'initial.txt').write_bytes((bp/'castle-initial.txt').read_bytes())
        save(out/'decisions.json',records)
        if j['mode']=='graph':
            old=Path(j['reference'])
            need(records==ref,'full graph-probe trajectory')
            for name in ('suffix-actions.txt','terminal.txt','initial.txt','root-request.json','prefix-actions.txt'):
                need((out/name).read_bytes()==(old/name).read_bytes(),'graph probe parity '+name)
            report['graph']=proof_graph(src,proof,records[step-1],load(out/'root-meta.json')['prefix_side_actions'])
        elif j['mode']=='replay':
            old=Path(j['reference'])
            need(records==ref,'full replay trajectory')
            for name in ('suffix-actions.txt','terminal.txt','initial.txt','root-request.json','prefix-actions.txt'):
                need((out/name).read_bytes()==(old/name).read_bytes(),'benchmark replay parity '+name)
            need(not snap.exists(),'unexpected capture in benchmark replay')
        else:
            report['snapshot']=snapshot(out,step)
        report.update(status='PASS',decisions=len(records),decision_sha256=digest(encoded(records)),native_sha256=digest(encoded(native)),
                      terminal=terminal,wall_seconds=time.monotonic()-started)
        print('SNAPSHOT001_WARM_PASS',j['mode'],step,len(records),flush=True)
    except BaseException as e:report.update(error=repr(e),matched=len(records));raise
    finally:
        if proc is not None:D.stop_group(proc)
        save(out/'result.json',report)

def adapted_cold():
    p=Path(R.__file__)
    raw=p.read_bytes()
    need(hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()==COLD_BLOB,'R1C controller source pin')
    s=inspect.getsource(R.cold)
    def once(old,new):
        nonlocal s
        need(s.count(old)==1,'cold adapter anchor');s=s.replace(old,new,1)
    once("    weight=rt/'weights.json';need(sha(weight)==S.D.MODEL_SHA,'model identity')",
         "    weight=a.weights;need(sha(weight)==SNAP_B,'model identity')")
    once("    archive=Path(spec['job']['archive']);files=read_archive(archive)",
         "    files={'battle/castle-initial.txt':(a.package/'initial.txt').read_bytes()}")
    ns=dict(R.__dict__,SNAP_B=B)
    exec(compile(s,str(p)+'::snapshot001','exec'),ns)
    return ns['cold']

def cold(a,j):
    package=Path(j['package']);src=package/'roots/root-0';m=load(src/'manifest.json')
    refdir=Path(j['reference']);reference=load(refdir/'decisions.json')
    ref=load(refdir/'result.json');need(ref['status']=='PASS','warm reference')
    need(digest(encoded(reference))==ref['decision_sha256'],'warm reference hash')
    need(reference[m['step']-1]['request_sha256']==m['root_request_sha256'],'root reference identity')
    for k,v in m['files'].items():need(sha(src/k)==v['sha256'] and (src/k).stat().st_size==v['bytes'],'root file pin '+k)
    saved=package/'histories'
    for k,v in load(package/'histories.json').items():need(sha(saved/k)==v,'history pin')
    campaign=a.out/'campaign';plan=campaign/'plans/root-0';plan.mkdir(parents=True)
    for name in ('suffix-actions.txt','terminal.txt'):
        (plan/('expected-actions.txt' if name=='suffix-actions.txt' else 'expected-terminal.txt')).write_bytes((refdir/name).read_bytes())
    # F.verify_suffix compares root post-state and the entire native action/HIT suffix.
    expected=dict(suffix=len(reference)-m['step']+1,terminal=ref['terminal'],
        root_post={k:ref['snapshot']['post'][k]['sha256'] for k in ('battle','units','randomizer')})
    save(plan/'expected.json',expected)
    action=reference[m['step']-1]['chosen']
    # root-0 is a private transport slot; real identity is the manifest/request digest.
    opts=SimpleNamespace(runtime=a.runtime,weights=a.weights,package=package,roots=package/'roots',
        campaign=campaign,run=a.out,id=0,seed=j['seed'],action=action)
    R.C.choose=lambda original,row,previous,z,tactical:original(row,previous,z,tactical)
    started=time.monotonic()
    report=dict(status='FAILED',root_id=j['root_id'],seed=j['seed'],variant=j['variant'],action=action,step=m['step'])
    try:
        z=adapted_cold()(opts,src,m,{},reference,saved,{'suffix_actions':expected['suffix']})
        need(z['status']=='PASS' and z['bootstrap_actions']==0,'cold receipt')
        if not j['seed']:
            need(z['decision_sha256']==digest(encoded(reference[m['step']-1:])),'full unseeded parity')
            need(z['root_post']==expected['root_post'],'root post parity')
        report.update(z,root_id=j['root_id'],variant=j['variant'],snapshot_sha256=m['root_request_sha256'],wall_seconds=time.monotonic()-started)
        print('SNAPSHOT001_COLD_PASS',j['root_id'],j['variant'],j['seed'],z['executed'],flush=True)
    except BaseException as e:report['error']=repr(e);raise
    finally:save(a.out/'result.json',report)

def main():
    p=argparse.ArgumentParser()
    for k in ('runtime','weights','out','job'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args();clean();inputs(a);j=load(a.job)
    if j['mode']=='cold':cold(a,j)
    else:warm(a,j)
if __name__=='__main__':main()
