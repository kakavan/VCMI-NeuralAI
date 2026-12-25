#!/usr/bin/env python3
"""Five file-only restored roots; one untouched bootstrap battle as isolation control."""
import argparse,hashlib,json,os,subprocess,sys,re
from native_replay042 import events
from pathlib import Path
from types import SimpleNamespace
import search051 as S
from import_human041 import atomic,encoded,need
from prepare_roots_r1b import ROOTS,KEYS,sha,load

REPORT='9b5684c971962beb3185ae2a5f7931ddc6515547454ec3193c9b73a9e7f89019'

def prepare(a):
    plans=a.run/'plans';plans.mkdir()
    report=load(a.roots/'report.json')
    old=load(a.root/'castle-checkpoint-search-r1a/20261224-234626-28303/report.json')
    need(sha(a.root/'castle-checkpoint-search-r1a/20261224-234626-28303/report.json')=='da4781261876760f4fa4357be39adf0485a7a4da3d8a7b3e2face5e056e29c03','R1A source pin')
    for m in report['roots']:
        name=f"root-{m['root']}";dst=plans/name;dst.mkdir()
        slot=Path(m['source_slot']);spec=load(slot/'job.json');r=load(slot/'receipt.json')
        need(S.signature(r)==spec['expected'],'old terminal signature')
        native=Path(r['run']);need(native.resolve().is_relative_to(slot.resolve()),'old run path')
        decisions=[json.loads(l) for l in (native/'decisions.jsonl').read_text().splitlines()]
        need(len(decisions)==r['decisions'],'reference length')
        from import_human041 import digest
        need(digest(encoded(decisions))==r['decision_sha256'],'reference decision hash')
        lines=events((native/'battle/actions.txt').read_bytes())
        accepted=[l.split(' | ')[0] for l in lines if l.startswith('ACTION ')]
        need(len(accepted)==len(decisions) and digest(encoded(accepted))==r['action_sha256'],'reference action hash')
        indices=[i for i,l in enumerate(lines) if l.startswith('ACTION ')]
        start=m['step']-1
        suffix=[l for l in lines[indices[start]:] if l.startswith(('ACTION ','HIT '))]
        actions=accepted[start:]
        plan=[str(len(actions))]
        for line,row in zip(actions,decisions[start:]):
            need(line.startswith('ACTION ') and line.endswith(' valid=1'),'native accepted line')
            txt=line[7:-8]
            match=re.fullmatch(r"\{BattleAction: side '([01])', stackNumber '(\d+)', actionType '(\d+)', actionSubtype '-1', target \{([^}]*)\}\}",txt)
            need(match is not None,'unsupported recorded action '+txt)
            side,actor,kind,targets=match.groups()
            need(int(side)==row['side'],'reference side')
            need(not targets or targets.endswith(','),'target terminator')
            items=targets[:-1].split(',') if targets else []
            need(len(items)<=2,'target count')
            numbers=[int(side),int(actor),int(kind),len(items)]
            for t in items:
                q=t.split('@')
                need(len(q) in (1,2) and all(x.isdecimal() for x in q),'target syntax')
                numbers.extend((-1000,int(q[0])) if len(q)==1 else (int(q[0]),int(q[1])))
            plan.extend([' '.join(map(str,numbers)),txt])
        (dst/'actions.plan').write_text('\n'.join(plan)+'\n')
        (dst/'expected-actions.txt').write_text('\n'.join(suffix)+'\n')
        (dst/'expected-terminal.txt').write_bytes((native/'battle/castle-terminal.txt').read_bytes())
        oldrow=next(x for x in old['rows'] if x['root']==m['root'] and x['action']==spec['action'] and x['repeat']==spec['rep'])
        expected={k:oldrow['snapshot']['post'][k]['sha256'] for k in ('battle','units','randomizer')}
        (dst/'expected.json').write_text(json.dumps(dict(suffix=len(actions),terminal=r['terminal'],root_post=expected,reference_signature=S.signature(r)),indent=2)+'\n')

def verify_suffix(a,name,out):
    plan=a.run/'plans'/name
    expected=load(plan/'expected.json')
    actual=[l for l in events((out/'suffix-actions.txt').read_bytes()) if l.startswith(('ACTION ','HIT '))]
    reference=(plan/'expected-actions.txt').read_text().splitlines()
    need(actual==reference,'suffix native action/HIT divergence '+name)
    need(sum(l.startswith('ACTION ') for l in actual)==expected['suffix'],'suffix count '+name)
    aterm=(out/'suffix-terminal.txt').read_text().splitlines()
    eterm=(plan/'expected-terminal.txt').read_text().splitlines()
    need(aterm[0]==eterm[0] and sorted(aterm[1:])==sorted(eterm[1:]),'terminal stacks '+name)
    for k,h in expected['root_post'].items():need(sha(out/f'root-post-{k}.bin')==h,'root resolution '+name+'/'+k)
    progress=(out/'suffix-progress.txt').read_text().splitlines()
    need(len(progress)==expected['suffix']+1 and progress[-1].startswith(f"TERMINAL {expected['suffix']} prefix_executed=0 packs="),'native progress '+name)
    return dict(suffix_actions=expected['suffix'],events=len(actual),terminal=expected['terminal'],root_post=expected['root_post'])

def worker(a):
    proof=a.run/'proof';proof.mkdir()
    os.environ['VCMI_CHECKPOINT_R1B_ROOTS']=str(a.roots)
    os.environ['VCMI_CHECKPOINT_R1B_PROOF']=str(proof)
    os.environ['VCMI_CHECKPOINT_R1B_PLANS']=str(a.run/'plans')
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
        result.append(dict(root=m['root'],step=m['step'],round=expected_round,actor=expected_actor,restored=hashes,prefix_executed=0,**verify_suffix(a,name,out)))
        print('R1B_COLD_MATCH',m['root'],m['step'],flush=True)
    atomic(a.run/'cold-result.json',encoded(dict(status='R1B_RECORDED_SUFFIX_PASS',recorded_suffix_verified=True,autonomous_continuation_verified=False,roots=result,bootstrap_signature=S.signature(receipt),full_terminal_checkpoint_verified=False,training_labels=0)))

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
        prepare(a)
        cmd=['bwrap','--die-with-parent','--unshare-pid','--unshare-net','--ro-bind','/','/','--dev','/dev','--proc','/proc','--tmpfs','/tmp','--bind',str(a.run),str(a.run),'--',sys.executable,'-u',str(Path(__file__).resolve()),'--worker']
        for k in ('root','runtime','roots','run'):cmd+=['--'+k,str(getattr(a,k))]
        subprocess.run(cmd,check=True,timeout=1950)
        report.update(load(a.run/'cold-result.json'))
    except BaseException as e:
        report['error']=repr(e);raise
    finally:
        atomic(a.run/'report.json',encoded(report))
        print('R1B_SUFFIX_SUMMARY',a.run/'report.json',report['status'],flush=True)
if __name__=='__main__':main()
