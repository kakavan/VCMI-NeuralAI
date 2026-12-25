#!/usr/bin/env python3
"""Five file-only restored roots; one untouched bootstrap battle as isolation control."""
import argparse,hashlib,json,os,subprocess,sys
from pathlib import Path
from types import SimpleNamespace
import search051 as S
from import_human041 import atomic,encoded,need
from prepare_roots_r1b import ROOTS,KEYS,sha,load

REPORT='9b5684c971962beb3185ae2a5f7931ddc6515547454ec3193c9b73a9e7f89019'
def worker(a):
    proof=a.run/'proof';proof.mkdir()
    os.environ['VCMI_CHECKPOINT_R1B_ROOTS']=str(a.roots)
    os.environ['VCMI_CHECKPOINT_R1B_PROOF']=str(proof)
    for k in ('VCMI_CHECKPOINT_SEARCH_DIR','VCMI_CHECKPOINT_SEARCH_STEP'):
        os.environ.pop(k,None)
    spec=load(a.roots/'root-0/job.json')
    job=a.run/'job.json';atomic(job,encoded(spec['job']))
    S.worker(SimpleNamespace(root=a.root,runtime=a.runtime,slot=a.run,job=job,action=spec['action']))
    receipt=load(a.run/'receipt.json')
    need(S.signature(receipt)==spec['expected'],'bootstrap terminal mismatch')
    need({p.name for p in proof.iterdir()}=={f'root-{k}' for k in ROOTS},'cold proof coverage')
    report=load(a.roots/'report.json')
    result=[]
    for m in report['roots']:
        name=f"root-{m['root']}";out=proof/name;src=a.roots/name
        expected_round,expected_actor=map(int,(src/'before.txt').read_text().splitlines()[0].split())
        need((out/'receipt.txt').read_text()==f'R1B_COLD_MATCH {expected_round} {expected_actor}\n','actor receipt')
        need((out/'isolation.txt').read_text()=='R1B_ORIGINAL_UNCHANGED prefix_executed=0\n','isolation')
        hashes={}
        for k in ('battle.bin','units.bin','randomizer.bin'):
            need(sha(out/k)==m['files'][k]['sha256'],'restored bytes '+name+'/'+k)
            hashes[k]=sha(out/k)
        result.append(dict(root=m['root'],step=m['step'],round=expected_round,actor=expected_actor,restored=hashes,prefix_executed=0))
        print('R1B_COLD_MATCH',m['root'],m['step'],flush=True)
    atomic(a.run/'cold-result.json',encoded(dict(status='R1B_COLD_LOAD_PASS',roots=result,bootstrap_signature=S.signature(receipt),full_terminal_checkpoint_verified=False,training_labels=0)))

def main():
    p=argparse.ArgumentParser()
    for k in ('root','runtime','roots','run'):p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--worker',action='store_true');a=p.parse_args()
    if a.worker:worker(a);return
    need(sha(a.roots/'report.json')==REPORT,'approved root package report')
    r=load(a.roots/'report.json')
    need(r['status']=='R1B_ROOT_PACKAGES_READY' and len(r['roots'])==5,'root inventory')
    for m in r['roots']:
        src=a.roots/f"root-{m['root']}"
        for k,f in m['files'].items():need(sha(src/k)==f['sha256'] and (src/k).stat().st_size==f['bytes'],'root file identity '+str(src/k))
    a.run.mkdir(parents=True,exist_ok=False)
    report=dict(status='FAILED_OR_INTERRUPTED',full_terminal_checkpoint_verified=False,training_labels=0,source_report_sha256=REPORT)
    try:
        cmd=['bwrap','--die-with-parent','--unshare-pid','--unshare-net','--ro-bind','/','/','--dev','/dev','--proc','/proc','--tmpfs','/tmp','--bind',str(a.run),str(a.run),'--',sys.executable,'-u',str(Path(__file__).resolve()),'--worker']
        for k in ('root','runtime','roots','run'):cmd+=['--'+k,str(getattr(a,k))]
        subprocess.run(cmd,check=True,timeout=1950)
        report.update(load(a.run/'cold-result.json'))
    except BaseException as e:
        report['error']=repr(e);raise
    finally:
        atomic(a.run/'report.json',encoded(report))
        print('R1B_COLD_SUMMARY',a.run/'report.json',report['status'],flush=True)
if __name__=='__main__':main()
