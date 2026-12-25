#!/usr/bin/env python3
"""R1B.0: extract verified reusable root packages from existing R1A runs.
No engine execution, no training, no change to recorded source files.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil

R1A_REPORT='da4781261876760f4fa4357be39adf0485a7a4da3d8a7b3e2face5e056e29c03'
SESSION='20261224-234626-28303'
ROOTS={0:3,7:9,24:25,39:41,48:53}
KEYS=('world.bin','battle.bin','units.bin','randomizer.bin','derived.txt','units.txt','before.txt')
SIG=('decision_sha256','action_sha256','terminal','decisions','side_decisions')

def need(ok,msg):
    if not ok:raise ValueError(msg)
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def load(p):return json.loads(p.read_bytes())
def save(p,z):p.write_text(json.dumps(z,indent=2,sort_keys=True,allow_nan=False)+'\n')
def rows(p):return [json.loads(l) for l in p.read_text().splitlines()]
def copy(src,dst):
    need(src.is_file() and src.stat().st_size>0,'missing/empty '+str(src))
    shutil.copy2(src,dst)
    need(sha(src)==sha(dst),'copy hash '+str(dst))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    a=p.parse_args()
    base=a.root/'castle-checkpoint-search-r1a'/SESSION
    a.out.mkdir(parents=True,exist_ok=False)
    report={'status':'FAILED_OR_INTERRUPTED','roots':[],'training_labels':0,'full_terminal_checkpoint_verified':False,
            'engine_runs':0,'source_report_sha256':R1A_REPORT}
    try:
        need(sha(base/'report.json')==R1A_REPORT,'approved R1A report hash')
        old=load(base/'report.json')
        need(old['status']=='CHECKPOINT_SEARCH_R1A_PASS' and len(old['rows'])==30,'R1A report coverage')
        report['binary_sha256']=old['binary_sha256']
        for k,v in old['binary_sha256'].items():
            need(sha(a.root/'programs/checkpoint-search-r1a-runtime/bin'/k)==v,'native runtime hash '+k)
        for root,step in ROOTS.items():
            group=[r for r in old['rows'] if r['root']==root]
            need(len(group)==6 and all(r['step']==step for r in group),'root coverage')
            expected_root=group[0]['snapshot']['root']
            need(all(all(r['snapshot']['root'][k]==expected_root[k] for k in KEYS[:-1]) for r in group),'root identity')
            chosen=None
            for r in group:
                slot=base/f"r{root}-a{r['action']}-rep{r['repeat']}"
                spec=load(slot/'job.json')
                need((spec['root'],spec['action'],spec['rep'])==(root,r['action'],r['repeat']),'job identity')
                snap=slot/'snapshots'/str(step)
                for k in KEYS:need(sha(snap/k)==r['snapshot']['root'][k],'raw snapshot hash '+str(snap/k))
                need((snap/'accepted.txt').read_text()=='R1A_MATCH\n','accepted receipt')
                for k in ('battle','units','randomizer'):
                    post=snap/f'post-{k}.bin';shadow=snap/f'shadow-post-{k}.bin'
                    need(sha(post)==sha(shadow)==r['snapshot']['post'][k]['sha256'],'raw post mismatch')
                if r['action']==spec['job']['original'] and r['repeat']==1:
                    need(chosen is None,'duplicate original')
                    chosen=(r,slot,snap,spec)
            need(chosen is not None,'original slot')
            r,slot,snap,spec=chosen
            receipt=load(slot/'receipt.json')
            need([receipt[k] for k in SIG]==r['signature'],'terminal receipt')
            native=Path(receipt['run']).resolve()
            need(native.is_relative_to(slot.resolve()),'native run path')
            decisions=rows(native/'decisions.jsonl')
            need(len(decisions)==receipt['decisions'] and [x['step'] for x in decisions]==list(range(1,len(decisions)+1)),'decision coverage')
            prefix=decisions[:step-1];rr=decisions[step-1]
            need(rr['request_sha256']==spec['job']['sha'] and rr['chosen']==spec['job']['original'],'root request identity')
            counts=[0,0]
            raw=(native/'battle/actions.txt').read_bytes()
            lines=raw.splitlines(keepends=True)
            indices=[i for i,l in enumerate(lines) if l.startswith(b'ACTION ')]
            need(len(indices)==len(decisions),'native actions coverage')
            for d,idx in zip(decisions[:step],indices[:step]):
                side=d['side'];counts[side]+=1
                need(d['serial']==counts[side],'side serial')
                f=native/'bridge'/f'side-{side}'/f"accepted-{d['serial']}.txt"
                expected=b'ACTION '+f.read_bytes().strip()+b' valid=1'
                need(lines[idx].split(b' | ')[0].strip()==expected,'accepted action mismatch')
            need((snap/'before.txt').read_text().splitlines()[1].encode()==(native/'bridge'/f"side-{rr['side']}"/f"accepted-{rr['serial']}.txt").read_bytes().strip(),'native root action')
            dst=a.out/f'root-{root}';dst.mkdir()
            for k in KEYS:copy(snap/k,dst/k)
            (dst/'prefix-actions.txt').write_bytes(b''.join(lines[:indices[step-1]]))
            save(dst/'prefix-decisions.json',prefix)
            save(dst/'root-decision.json',rr)
            save(dst/'job.json',spec)
            folder=native/'bridge'/f"side-{rr['side']}"
            request=folder/f"request-{rr['serial']}.json"
            need(sha(request)==rr['request_sha256'],'raw root request')
            copy(request,dst/'root-request.json')
            copy(folder/f"render-{rr['serial']}.txt",dst/'root-render.txt')
            # Preserve the last known observation per side, not a claim of serialized AI state.
            for side in (0,1):
                prev=[x for x in prefix if x['side']==side]
                if prev:
                    last=prev[-1];folder=native/'bridge'/f'side-{side}'
                    f=folder/f"request-{last['serial']}.json"
                    need(sha(f)==last['request_sha256'],'previous observation')
                    copy(f,dst/f'previous-side-{side}-request.json')
            counts[rr['side']]-=1
            manifest={'root':root,'step':step,'root_side':rr['side'],'root_serial':rr['serial'],
                      'prefix_side_actions':counts,'next_serial':[n+1 for n in counts],
                      'root_request_sha256':rr['request_sha256'],'source_slot':str(slot),
                      'files':{f.name:{'sha256':sha(f),'bytes':f.stat().st_size} for f in sorted(dst.iterdir())}}
            save(dst/'manifest.json',manifest)
            report['roots'].append(manifest)
            print('R1B_ROOT_PACKAGE',root,step,'prefix',counts,'bytes',sum(x['bytes'] for x in manifest['files'].values()),flush=True)
        report['status']='R1B_ROOT_PACKAGES_READY'
        report['scope']='raw checkpoint and prefix/history packages only; fresh engine load, client AI history restoration and terminal parity unverified'
    except BaseException as e:
        report['error']=repr(e);raise
    finally:
        save(a.out/'report.json',report)
        print('R1B_SUMMARY',a.out/'report.json',report['status'],flush=True)
if __name__=='__main__':main()
