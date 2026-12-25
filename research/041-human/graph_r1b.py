#!/usr/bin/env python3
"""Five active-side graph proofs using the approved R1A original branches."""
import argparse,hashlib,json,os,subprocess,sys
from pathlib import Path
from types import SimpleNamespace
import search051 as S
from import_human041 import atomic,encoded,need
from prepare_roots_r1b import ROOTS,sha,load

REPORT='9b5684c971962beb3185ae2a5f7931ddc6515547454ec3193c9b73a9e7f89019'
def worker(a):
    src=a.roots/f'root-{a.id}';slot=a.run/f'root-{a.id}'
    proof=slot/'proof';proof.mkdir()
    m=load(src/'manifest.json')
    r=load(src/'root-decision.json')
    os.environ.update(VCMI_R1B_GRAPH_ROOT=str(src),VCMI_R1B_GRAPH_OUT=str(proof),
                      VCMI_R1B_GRAPH_SIDE=str(r['side']),VCMI_R1B_GRAPH_SERIAL=str(r['serial']))
    for k in ('VCMI_CHECKPOINT_SEARCH_DIR','VCMI_CHECKPOINT_SEARCH_STEP','VCMI_CHECKPOINT_R1B_ROOTS','VCMI_CHECKPOINT_R1B_PROOF','VCMI_CHECKPOINT_R1B_PLANS'):
        os.environ.pop(k,None)
    spec=load(src/'job.json');job=slot/'job.json';atomic(job,encoded(spec['job']))
    S.worker(SimpleNamespace(root=a.root,runtime=a.runtime,slot=slot,job=job,action=spec['action']))
    receipt=load(slot/'receipt.json')
    need(S.signature(receipt)==spec['expected'],'reference terminal signature')
    for k in ('battle.bin','units.bin','randomizer.bin'):
        need(sha(proof/k)==m['files'][k]['sha256'],'restored '+k)
    words=(proof/'graph-proof.txt').read_text().split()
    need(len(words)==4 and words[0]=='R1B_GRAPH_MATCH','graph receipt')
    nodes,edges,legal=map(int,words[1:]);need(nodes>0 and edges>0 and legal>0,'empty graph')
    history=(proof/'history.txt').read_text().splitlines()
    side,serial,round,actor=map(int,history[0].split())
    eround,eactor=map(int,(src/'before.txt').read_text().splitlines()[0].split())
    need((side,serial,round,actor)==(r['side'],r['serial'],eround,eactor),'history identity')
    values=list(map(int,history[1].split()));need(len(values)==20,'history fields')
    need(values[4]==values[0]+values[2] and values[5]==values[1]+values[3] and values[10]==values[6]+values[8] and values[11]==values[7]+values[9],'history totals')
    commands={}
    for line in (proof/'legal-actions.txt').read_text().splitlines():
        key,value=line.split(' ',1);need(int(key) not in commands,'duplicate legal id');commands[int(key)]=value
    q=load(src/'root-request.json')
    need(list(commands)==q['graph']['active_action_ids'] and len(commands)==legal,'recorded legal mapping')
    need(commands[r['chosen']]==(src/'before.txt').read_text().splitlines()[1],'recorded selected action')
    z=dict(root=a.id,step=m['step'],side=side,serial=serial,round=round,actor=actor,nodes=nodes,edges=edges,legal=legal,
           history=values,reference_signature=S.signature(receipt),training_labels=0)
    atomic(slot/'graph-result.json',encoded(z))
    print('R1B_GRAPH_MATCH',a.id,nodes,edges,legal,flush=True)
def main():
    p=argparse.ArgumentParser()
    for k in ('root','runtime','roots','run'):p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--id',type=int,choices=list(ROOTS));a=p.parse_args()
    if a.id is not None:worker(a);return
    need(sha(a.roots/'report.json')==REPORT,'approved root package report')
    r=load(a.roots/'report.json');need(r['status']=='R1B_ROOT_PACKAGES_READY' and len(r['roots'])==5,'root inventory')
    for m in r['roots']:
        for k,f in m['files'].items():need(sha(a.roots/f"root-{m['root']}"/k)==f['sha256'],'root file pin')
    a.run.mkdir(parents=True,exist_ok=False)
    report=dict(status='FAILED_OR_INTERRUPTED',roots=[],source_report_sha256=REPORT,training_labels=0,autonomous_continuation_verified=False)
    try:
        # Fail at the first discrepancy; five separate isolated processes.
        for id in ROOTS:
            slot=a.run/f'root-{id}';slot.mkdir()
            cmd=['bwrap','--die-with-parent','--unshare-pid','--unshare-net','--ro-bind','/','/','--dev','/dev','--proc','/proc','--tmpfs','/tmp','--bind',str(slot),str(slot),'--',sys.executable,'-u',str(Path(__file__).resolve()),'--id',str(id)]
            for k in ('root','runtime','roots','run'):cmd+=['--'+k,str(getattr(a,k))]
            with (slot/'worker.log').open('wb') as log:
                proc=subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,timeout=1950)
            need(proc.returncode==0,'graph worker failed '+str(slot))
            z=load(slot/'graph-result.json');report['roots'].append(z)
            print('R1B_GRAPH_ROOT_PASS',id,'nodes',z['nodes'],'edges',z['edges'],'actions',z['legal'],flush=True)
        report['status']='R1B_COLD_GRAPH_PASS'
    except BaseException as e:
        report['error']=repr(e);raise
    finally:
        atomic(a.run/'report.json',encoded(report));print('R1B_GRAPH_SUMMARY',a.run/'report.json',report['status'],flush=True)
if __name__=='__main__':main()
