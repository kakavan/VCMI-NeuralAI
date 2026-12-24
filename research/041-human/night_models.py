#!/usr/bin/env python3
"""Night R1: train isolated reviewer candidates, screen, independently confirm."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from night_rank import select

REVIEW='91c2aa8e48bf424ceabec14520a1246ad65ea249'
GEN=(12,18,24,30)
BASE_B='0c471bc85ff9c0cbac2c7ac62a34c478faf4d49885fe05aef1feb03d8f2db1bd'
SEEDS={'exam':1790501,'holdout':1890501}
def need(ok,msg):
    if not ok:raise ValueError(msg)
def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
    return h.hexdigest()
def save(p,z):
    p=Path(p);tmp=p.with_suffix('.tmp');tmp.write_text(json.dumps(z,indent=2,allow_nan=False)+'\n');tmp.replace(p)
def resources(path,min_ram=24):
    mem=int(next(x.split()[1] for x in Path('/proc/meminfo').read_text().splitlines() if x.startswith('MemAvailable:')))
    free=shutil.disk_usage(path).free
    need(mem>=min_ram*1024**2,f'available RAM below {min_ram} GiB')
    need(free>=100*1024**3,'disk reserve below 100 GiB')
    return dict(available_ram_gib=mem/1024**2,free_disk_gib=free/1024**3)
def main():
    p=argparse.ArgumentParser()
    for n in ('root','review','out','gate'):p.add_argument('--'+n,type=Path,required=True)
    p.add_argument('--stage',choices=('all','screen','holdout'),default='all')
    a=p.parse_args()
    need(not sys.flags.optimize,'assertions must be enabled')
    need(sha(a.gate)=='da4781261876760f4fa4357be39adf0485a7a4da3d8a7b3e2face5e056e29c03','approved R1A report identity')
    gate=json.loads(a.gate.read_text())
    need(gate['status']=='CHECKPOINT_SEARCH_R1A_PASS' and gate['planned']==len(gate['rows'])==30,'R1A gate incomplete')
    need(subprocess.check_output(['git','-C',str(a.review),'rev-parse','HEAD'],text=True).strip()==REVIEW,'reviewer commit')
    need(not subprocess.check_output(['git','-C',str(a.review),'status','--porcelain','--untracked-files=no'],text=True).strip(),'reviewer tracked changes')
    for k in ('OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS'):os.environ[k]='1'
    sys.path.insert(0,str(a.review/'research/036-progress'))
    import warmfit as W
    import pairs
    import exam
    W.out_dir=lambda root:a.out
    state=W.state_dir(a.root)
    baseline=a.out/'baseline'
    names=[f'{k}{n}' for n in GEN for k in ('cold','warm')]
    def check_inputs():
        meta=json.loads((a.out/'inputs.json').read_text())
        for path,h in meta['files'].items():need(sha(path)==h,'training input changed '+path)
        for t in W.TEAMS:
            need(sha(baseline/t/'weights.json')==meta['baseline'][t],'baseline changed')
        for n in GEN:
            for kind in ('cold','warm'):
                folder=a.out/'pairs'/f'{kind}{n}'
                receipt=json.loads((folder/'candidate.json').read_text())
                need(receipt['corpus_generation']==n,'candidate corpus generation')
                for t in W.TEAMS:
                    need(receipt['teams'][t]['corpus_sha256']==meta['corpus'][f'{n}/{t}'],'candidate corpus hash')
                    need(sha(folder/t/'weights.json')==receipt['teams'][t]['model_sha256'],'candidate weight hash')
    def execute_exam(stage):
        check_inputs()
        resources(a.root)
        # Reuse the reviewed engine/lifecycle. Add a conservative gate before each battle.
        import castle_pilot011 as P
        original=P.L.invoke
        def guarded(*args,**kwargs):
            resources(a.root,8)
            return original(*args,**kwargs)
        P.L.invoke=guarded
        exam.SEEDS=dict(SEEDS)
        chosen=names if stage=='screen' else sorted(set(json.loads((a.out/'selection.json').read_text())['selected'].values()))
        need(chosen,'empty exam')
        args=['exam.py','--root',str(a.root),'--run',stage,'--set','exam' if stage=='screen' else 'holdout',
              '--seeds','8' if stage=='screen' else '16','--workers','8','--candidate',f'baseline=dir:{baseline}']
        for name in chosen:args+=['--candidate',f'{name}=dir:{a.out/"pairs"/name}']
        sys.argv=args
        rc=exam.main()
        need(rc==0,'exam failed or incomplete')
        check_inputs()
        return 0
    if a.stage!='all':return execute_exam(a.stage)
    a.out.mkdir(parents=True,exist_ok=False)
    report=dict(status='FAILED_OR_INTERRUPTED',stage='preflight',training_labels_from_search051=0,gate_sha256=sha(a.gate),review_commit=REVIEW,seed_sets=SEEDS,wrapper_sha256=sha(__file__),promotion=False)
    def write():save(a.out/'night-report.json',report)
    write()
    def stage(name):
        report.update(stage=name,resources=resources(a.root))
        write()
        print('NIGHT_STAGE',name,report['resources'],flush=True)
    def child(stage_name):
        cmd=[sys.executable,'-u',str(Path(__file__).resolve()),'--root',str(a.root),'--review',str(a.review),'--out',str(a.out),'--gate',str(a.gate),'--stage',stage_name]
        subprocess.run(cmd,check=True)
    try:
        # Distinct fixed ranges; reject collisions with existing exam manifests in these research areas.
        wanted=set(range(SEEDS['exam'],SEEDS['exam']+8))|set(range(SEEDS['holdout'],SEEDS['holdout']+16))
        for directory in ('progress036','champion040'):
            for path in (a.root/'data/factions/castle'/directory).rglob('manifest.json'):
                old=json.loads(path.read_text())
                old_seeds=old.get('seeds',[])
                if isinstance(old_seeds,list):
                    need(not wanted.intersection(s for s in old_seeds if isinstance(s,int)),'existing exam seed collision '+str(path))
        stage('train')
        lock=exam.exclusive(state/'night.lock')
        try:
            files={};corpus={};base={}
            latest=state/'latest.json';files[str(latest)]=sha(latest)
            for t in W.TEAMS:
                p=W.generation_weights(state,31,t);h=sha(p);files[str(p)]=h;base[t]=h
                dst=baseline/t/'weights.json';dst.parent.mkdir(parents=True);shutil.copy2(p,dst)
                for n in GEN:
                    p=W.generation_weights(state,n-1,t);files[str(p)]=sha(p)
                    hits=sorted(state.glob(f'*/G{n:04d}/{t}/experience.npz'))
                    hs={sha(p) for p in hits}
                    need(hits and len(hs)==1,'historical corpus missing or ambiguous')
                    corpus[f'{n}/{t}']=next(iter(hs))
                    for p in hits:files[str(p)]=corpus[f'{n}/{t}']
            need(base['B']==BASE_B,'G0031 B identity mismatch')
            save(a.out/'inputs.json',dict(files=files,corpus=corpus,baseline=base))
            pairs.build(a.root,list(GEN))
            check_inputs()
        finally:lock.close()
        stage('screen')
        child('screen')
        screen=a.out/'exam-screen/report.json'
        screen_data=json.loads(screen.read_text())
        selected,ranking=select(screen_data)
        # Compare recipes directly on the same historical corpora, not just against G0031.
        # The reviewer's paired bootstrap requires nonempty groups. A capped
        # comparison is not confirmation, so do not compute a complete-case verdict.
        if all(r['status']=='COMPLETE' for r in screen_data['battles']):
            recipe=dict(status='EXPLORATORY_SCREEN',rows=pairs.analyze(screen_data,exam.interval))
        else:
            recipe=dict(status='INCOMPLETE_ROUND_LIMIT',rows=[],capped=sum(r['status']!='COMPLETE' for r in screen_data['battles']))
        save(a.out/'warm-cold.json',recipe)
        report['recipe_comparison']=recipe
        save(a.out/'selection.json',dict(selected=selected,ranking=ranking,screen_sha256=sha(screen)))
        report.update(screen_battles=len(screen_data['battles']),selected=selected)
        write()
        if not selected:
            report.update(status='NIGHT_COMPLETE_NO_SCREEN_CANDIDATE',stage='complete');return 0
        stage('holdout')
        child('holdout')
        holdout=a.out/'holdout-holdout/report.json'
        z=json.loads(holdout.read_text())
        need(len(z['battles'])==len(z['candidates'])*2*3*16*2 and not z['initial_mismatch_seeds'],'holdout coverage or initial mismatch')
        need(set(z['seeds'])==set(range(SEEDS['holdout'],SEEDS['holdout']+16)),'holdout seed identity')
        need(not set(z['seeds']).intersection(screen_data['seeds']),'seed leakage')
        accepted=[v for v in z['primary_comparisons'] if selected.get(v['team'])==v['candidate']]
        need(len(accepted)==len(selected),'holdout selection coverage')
        report.update(holdout_battles=len(z['battles']),holdout_comparisons=accepted,
                      status='NIGHT_COMPLETE',stage='complete',confirmed_candidates=[v for v in accepted if v['verdict']=='BETTER'])
        return 0
    except BaseException as e:
        report['error']=repr(e);raise
    finally:
        write();print('NIGHT_SUMMARY',a.out/'night-report.json',report['status'],flush=True)
if __name__=='__main__':raise SystemExit(main())
