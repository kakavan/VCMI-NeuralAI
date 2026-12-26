#!/usr/bin/env python3
"""Export only the verified TACTIC003 research evidence; no engine run or source change."""
import argparse, hashlib, io, json, os, re, shutil, subprocess, tarfile, tempfile
from pathlib import Path

ARCHIVE_SHA='00f3e72f789c9e6e90656fce88101a6d39a4c762d4a037bf639eb8a04aa8afc9'
BRANCH='review/tactic003-20261226'
DEFAULT=Path('/mnt/pci1_hp/Projects/VCMI-NeuralAI/archives/tactic003-night-20261226-003039-499974.tar.gz')
TOP={'report.json','positions.json','outcomes.json','new-samples.json','inputs.json','source-summary.json','source-plan.json','branch-plan.json','human-episodes.json','human-notes.md','qwen-human.json','qwen-measured.json','qwen-memory-initial.json','qwen-memory-train.json','qwen-rules-train.json','qwen-frozen-selection.json','qwen-heldout.json','holdout-tactic003/report.json','holdout-tactic003/manifest.json'}
WEIGHTS={f'{name}/{team}/weights.json' for name in ('reference','ablation','candidate') for team in ('A','B')}
EXPERIENCE={f'candidate/{team}/new-experience.npz' for team in ('A','B')}
PROOF=re.compile(r'(?:holdout-tactic003/)?battles/[A-Za-z0-9_.-]+/(?:lifecycle\.json|battle/(?:result|reseed|root-roll|round-limit)\.json)\Z')

def need(ok,msg):
    if not ok: raise ValueError(msg)

def digest(raw):return hashlib.sha256(raw).hexdigest()

def file_sha(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def git(*args):return subprocess.check_output(['git',*args],text=True).strip()

def export(archive,dest):
    need(file_sha(archive)==ARCHIVE_SHA,'wrong source archive SHA256')
    need(not dest.exists(),'destination already exists; preserve it')
    dest.parent.mkdir(parents=True,exist_ok=True)
    stage=Path(tempfile.mkdtemp(prefix='.tactic003-',dir=dest.parent))
    seen={};manifest=None;selected=[];proofs=0
    try:
        with tarfile.open(archive,'r|gz') as src,tarfile.open(stage/'native-gym-receipts.tar.gz','w:gz',compresslevel=3) as proof:
            for m in src:
                if not m.isfile():continue
                name=m.name
                need(name not in seen and not name.startswith('/') and '..' not in Path(name).parts,'unsafe or duplicate entry '+name)
                raw=src.extractfile(m).read();need(len(raw)==m.size,'size mismatch '+name)
                seen[name]=(len(raw),digest(raw))
                if name=='manifest.json':manifest=json.loads(raw);(stage/'source-manifest.json').write_bytes(raw)
                elif name in TOP|WEIGHTS|EXPERIENCE:
                    p=stage/'original'/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw);selected.append(name)
                elif PROOF.fullmatch(name):
                    info=tarfile.TarInfo(name);info.size=len(raw);info.mode=0o644;proof.addfile(info,io.BytesIO(raw));proofs+=1
        need(manifest is not None and manifest['exit_code']==0,'archive manifest/exit')
        expected={r['path']:(r['bytes'],r['sha256']) for r in manifest['files']}
        need(len(expected)==len(manifest['files'])==26014,'manifest cardinality')
        need({k:v for k,v in seen.items() if k!='manifest.json'}==expected,'manifest coverage or digest mismatch')
        need(set(selected)==TOP|WEIGHTS|EXPERIENCE,'missing selected data')
        def load(name):return json.loads((stage/'original'/name).read_text())
        def save(path,obj):
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_text(json.dumps(obj,ensure_ascii=False,indent=1,allow_nan=False)+'\n')
        report=load('report.json');positions=load('positions.json');outcomes=load('outcomes.json');exam=load('holdout-tactic003/report.json')
        need(report['status']=='TACTIC003_COMPLETE' and report['branch_done']==6144 and report['branch_caps']==0,'campaign status')
        need(len(positions)==len(outcomes)==192 and len({p['root'] for p in positions})==192 and len(exam['battles'])==576,'position/exam coverage')
        by={b['id']:b for b in outcomes};need(len(by)==192,'duplicate root ID')
        index=[]
        for p in positions:
            b=by[p['id']];need(b['root']==p['root'] and b['group']==p['group'] and b['split']==p['split'] and b['team']==p['team'],'root identity')
            need(re.fullmatch(r'\d+-t\d+',p['id']) is not None,'root filename')
            pairs={(r['action'],r['seed'],r['policy']) for r in b['rows']}
            need(len(b['rows'])==len(pairs)==32 and pairs=={(aid,s,pol) for aid in p['menu'] for s in report['continuation_seeds'] for pol in ('greedy005','greedy025')},'paired coverage')
            need(all(r['status']=='COMPLETE' for r in b['rows']),'incomplete root')
            name=f"roots/{p['split']}/{p['id']}.json";save(stage/name,{'position':p,'outcomes':b})
            index.append({k:p[k] for k in ('id','root','seed','turn','side','team','split','stratum','actor_alias','group','baseline','menu') }|{'path':name,'round':p['context']['round']})
        save(stage/'root-index.json',index)
        for i in range(0,len(exam['battles']),48):save(stage/f'exam/battles-{i//48:02d}.json',exam['battles'][i:i+48])
        save(stage/'exam/summary.json',{k:v for k,v in exam.items() if k!='battles'})
        save(stage/'export-info.json',{'source_archive':archive.name,'source_sha256':ARCHIVE_SHA,'source_payloads':len(expected),'original_files':sorted(selected),'receipt_count':proofs,'derived_root_files':len(index),'exam_rows':len(exam['battles']),'limitations':'Original compact archive lacks full engine graphs, journals and historical corpora. Launch/server logs and unselected files not published. Derived files retain original split; no new tests.'})
        checks=[f'{file_sha(p)}  {p.relative_to(stage)}' for p in sorted(stage.rglob('*')) if p.is_file()]
        (stage/'SHA256SUMS').write_text('\n'.join(checks)+'\n')
        stage.rename(dest)
    except BaseException:
        shutil.rmtree(stage,ignore_errors=True);raise
    print('TACTIC003_EVIDENCE_READY',dest,'roots',len(index),'receipts',proofs,flush=True)

def main():
    p=argparse.ArgumentParser();p.add_argument('archive',nargs='?',type=Path,default=DEFAULT);p.add_argument('--export-only',type=Path,help='local destination; no Git operations');a=p.parse_args()
    if a.export_only:export(a.archive,a.export_only);return
    need(git('branch','--show-current')==BRANCH,'wrong review branch')
    need(not git('status','--porcelain'),'checkout must be clean')
    allowed={'git@github.com:kakavan/VCMI-NeuralAI','ssh://git@github.com/kakavan/VCMI-NeuralAI'}
    for args in (('remote','get-url','origin'),('remote','get-url','--push','origin')):
        need(git(*args).removesuffix('.git') in allowed,'origin must use the authorized GitHub SSH URL (fetch and push)')
    head=git('rev-parse','HEAD');remote=git('ls-remote','--heads','origin',f'refs/heads/{BRANCH}').split()
    need(remote==[head,f'refs/heads/{BRANCH}'],'review branch advanced; do not overwrite')
    dest=Path('review-evidence/tactic003-night')
    export(a.archive,dest)
    subprocess.run(['git','add','-f','--',str(dest)],check=True)
    subprocess.run(['git','commit','-m','Publish verified TACTIC003 night evidence for independent review'],check=True)
    subprocess.run(['git','push','origin',f'HEAD:refs/heads/{BRANCH}'],check=True)
    print('TACTIC003_EVIDENCE_PUBLISHED',git('rev-parse','HEAD'),flush=True)
if __name__=='__main__':main()
