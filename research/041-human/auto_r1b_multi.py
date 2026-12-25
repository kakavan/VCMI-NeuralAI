#!/usr/bin/env python3
"""R1B.5: strict autonomous parity across all five approved roots."""
import argparse,concurrent.futures,hashlib,json,os,subprocess,sys,time
from pathlib import Path
from types import SimpleNamespace
import graph_r1b as G
import suffix_r1b as F
import search051 as S
import continuation051 as C
from import_human041 import atomic,encoded,digest,need
from prepare_roots_r1b import sha,load

from prepare_roots_r1b import ROOTS
ID=None
SERVER_GATE='c2f765371a157d10c1b6f40dcac0fc55ce4c9cfcd1a789048e2a9a15ce07db38'
GATE='231879dfb6b76f8ffadfbbbc2fec7139cc4697ceb75b8901cdc0e2703e294810'
def history(path,side,count):
    fields=list(map(int,path.read_text().split()))
    need(len(fields)==23 and fields[:2]==[side,count],'portable history identity')
    mask=fields[2];v=fields[3:]
    need(0<=mask<1<<14 and (mask==0)==(count==0),'portable membership')
    need(v[4]==v[0]+v[2] and v[5]==v[1]+v[3] and v[10]==v[6]+v[8] and v[11]==v[7]+v[9],'portable stats')
    return fields

def controller(a,src,slot,bridge,proof,P,original,model,reference):
    prefix=(src/'prefix-actions.txt').read_text()
    m=load(src/'manifest.json')
    serial=m['next_serial'][:]
    start=m['step']-1
    deadline=time.monotonic()+1200
    trace=slot/'cold-decisions.jsonl'
    suffix=proof/f'root-{ID}'/'suffix-actions.txt'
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
            if index==start:aid=load(src/'root-decision.json')['chosen']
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

def worker(a):
    src=a.roots/f'root-{ID}'
    m=load(src/'manifest.json');spec=load(src/'job.json')
    capture=a.run/'capture';capture.mkdir()
    slot=capture/f'root-{ID}';slot.mkdir()
    histdir=slot/'histories';histdir.mkdir()
    os.environ['VCMI_R1B_HISTORY_DIR']=str(histdir)
    G.worker(SimpleNamespace(root=a.root,runtime=a.runtime,roots=a.roots,run=capture,id=ID))
    saved=slot/'proof'
    histories=[history(saved/f'state-{s}.txt',s,m['prefix_side_actions'][s]) for s in (0,1)]
    active=load(slot/'graph-result.json')
    need(histories[m['root_side']][3:]==active['history'],'active history parity')
    for key in ('VCMI_R1B_HISTORY_DIR','VCMI_R1B_GRAPH_ROOT','VCMI_R1B_GRAPH_OUT','VCMI_R1B_GRAPH_SIDE','VCMI_R1B_GRAPH_SERIAL'):
        os.environ.pop(key,None)
    # Plans serve solely as immutable post-run evidence, not the controller policy.
    F.prepare(a)
    oldslot=Path(m['source_slot']);receipt=load(oldslot/'receipt.json')
    native=Path(receipt['run']);need(native.resolve().is_relative_to(oldslot.resolve()),'reference path')
    reference=[json.loads(l) for l in (native/'decisions.jsonl').read_text().splitlines()]
    need(digest(encoded(reference))==receipt['decision_sha256'],'reference decisions')
    rt=a.runtime
    sys.path.insert(0,str(rt/'native-docs/research/039-native'))
    import play_native039 as P
    original=P.greedy
    need(digest((rt/'weights.json').read_bytes())==S.D.MODEL_SHA,'frozen weights')
    model=P.load(rt/'weights.json')
    cold=a.run/'cold';cold.mkdir()
    proof=cold/'proof';proof.mkdir()
    bridge=cold/'bridge';bridge.mkdir()
    for s in (0,1):(bridge/f'side-{s}').mkdir()
    os.environ.update(VCMI_CHECKPOINT_R1B_ROOTS=str(a.roots),VCMI_CHECKPOINT_R1B_PROOF=str(proof),
                      VCMI_CHECKPOINT_R1B_PLANS=str(a.run/'plans'),VCMI_R1B_COLD_HISTORIES=str(saved),
                      VCMI_R1B_COLD_BRIDGE=str(bridge),VCMI_R1B_COLD_ROOT=str(ID))
    job=cold/'job.json';atomic(job,encoded(spec['job']))
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        future=pool.submit(controller,a,src,cold,bridge,proof,P,original,model,reference)
        try:
            S.worker(SimpleNamespace(root=a.root,runtime=rt,slot=cold,job=job,action=spec['action']))
        except BaseException:
            for s in (0,1):(bridge/f'side-{s}'/'ERROR').write_text('bootstrap failed')
            raise
        n=future.result()
    need(S.signature(load(cold/'receipt.json'))==spec['expected'],'bootstrap isolation signature')
    result=F.verify_suffix(a,f'root-{ID}',proof/f'root-{ID}')
    need(result['suffix_actions']==n and n==len(reference)-m['step']+1,'autonomous suffix coverage')
    for k in ('battle.bin','units.bin','randomizer.bin'):
        need(sha(proof/f'root-{ID}'/k)==m['files'][k]['sha256'],'cold initial '+k)
    need((proof/f'root-{ID}'/'isolation.txt').read_text()=='R1B_ORIGINAL_UNCHANGED prefix_executed=0\n','isolation')
    rows=[json.loads(l) for l in (cold/'cold-decisions.jsonl').read_text().splitlines()]
    need(rows==reference[m['step']-1:],'complete autonomous decision sequence')
    atomic(a.run/'autonomous-result.json',encoded(dict(status='R1B_AUTONOMOUS_PILOT_PASS',root=ID,step=m['step'],
        history=histories,suffix_actions=n,model_chosen=n-1,prefix_executed=0,decision_sha256=digest(encoded(rows)),
        reference_suffix_sha256=digest(encoded(reference[m['step']-1:])),terminal=result['terminal'],training_labels=0)))

def main():
    global ID
    p=argparse.ArgumentParser()
    for k in ('root','runtime','roots','run'):p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--id',type=int,choices=list(ROOTS))
    p.add_argument('--worker',action='store_true');a=p.parse_args()
    if a.worker:
        need(a.id in ROOTS,'worker root selection');ID=a.id;worker(a);return
    approved=a.root/'castle-checkpoint-search-r1b-auto-r2-server/20261225-185034-259489/report.json'
    need(sha(approved)==SERVER_GATE and load(approved)['status']=='R1B_AUTONOMOUS_PILOT_PASS','server engine gate')
    graph=a.root/'castle-checkpoint-search-r1b-graph/20261225-173612-244100/report.json'
    need(sha(graph)==GATE and load(graph)['status']=='R1B_COLD_GRAPH_PASS','approved graph gate')
    need(sha(a.roots/'report.json')==G.REPORT,'approved package report')
    for m in load(a.roots/'report.json')['roots']:
        for k,f in m['files'].items():need(sha(a.roots/f"root-{m['root']}"/k)==f['sha256'],'root file pin')
    a.run.mkdir(parents=True,exist_ok=False)
    report=dict(status='FAILED_OR_INTERRUPTED',training_labels=0,source_server_report_sha256=SERVER_GATE,roots=[])
    try:
        # Independent lanes; the late pilot is a regression control, then four new roots.
        for root in (48,39,24,7,0):
            lane=a.run/f'root-{root}';lane.mkdir()
            cmd=['bwrap','--die-with-parent','--unshare-pid','--unshare-net','--ro-bind','/','/','--dev','/dev','--proc','/proc','--tmpfs','/tmp','--bind',str(lane),str(lane),'--',sys.executable,'-u',str(Path(__file__).resolve()),'--worker','--id',str(root)]
            for k in ('root','runtime','roots'):cmd+=['--'+k,str(getattr(a,k))]
            cmd+=['--run',str(lane)]
            print('R1B_MULTI_BEGIN',root,ROOTS[root],flush=True)
            started=time.monotonic()
            subprocess.run(cmd,check=True,timeout=3900)
            z=load(lane/'autonomous-result.json')
            need(z['status']=='R1B_AUTONOMOUS_PILOT_PASS' and z['root']==root and z['step']==ROOTS[root] and z['prefix_executed']==0,'lane receipt')
            report['roots'].append(dict(z,wall_seconds=time.monotonic()-started))
            print('R1B_MULTI_ROOT_PASS',root,len(report['roots']),'/',len(ROOTS),flush=True)
            atomic(a.run/'report.json',encoded(report))
        report['suffix_actions']=sum(z['suffix_actions'] for z in report['roots'])
        report['model_chosen']=sum(z['model_chosen'] for z in report['roots'])
        report['prefix_omitted']=sum(z['step']-1 for z in report['roots'])
        need((report['suffix_actions'],report['model_chosen'],report['prefix_omitted'])==(457,452,126),'aggregate coverage')
        report['status']='R1B_AUTONOMOUS_MULTI_PASS'
    except BaseException as e:report['error']=repr(e);raise
    finally:
        atomic(a.run/'report.json',encoded(report));print('R1B_MULTI_SUMMARY',a.run/'report.json',report['status'],flush=True)
if __name__=='__main__':main()
