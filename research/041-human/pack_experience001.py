#!/usr/bin/env python3
import hashlib,io,json,sys,tarfile
from pathlib import Path
run,log,out=map(Path,sys.argv[1:4]);rc=int(sys.argv[4])
files={}
if log.is_file():files['launch.log']=log
for name in ('code-ref.txt','report.json','anchor.json','incumbent.json','candidate.json','training.json','evaluation.json','regression-plan.json','control-plan.json','branch-plan.json','repeat-plan.json','evaluation-plan.json','experience-pairs.jsonl','cases.json','roots.json','plan.json','reply-plan.json','repeat-plan.json','paired-summary.json','source-plan.json','initial-policy.json','smoke-summary.json','damage-summary.json','regression-damage-summary.json','sequence-summary.json','regression-sequence-summary.json','queue-summary.json','regression-queue-summary.json','reach-summary.json','regression-reach-summary.json','mismatches.json'):
    if (run/name).is_file():files[name]=run/name
for p in run.rglob('*'):
    if not p.is_file():continue
    rel=p.relative_to(run);parts=rel.parts
    include=('package' in parts or 'contracts' in parts or 'captures' in parts or p.name in ('result.json','job.json','seal.json','policy-state.json','contract.json','parity-result.json','worker.log','root-request.json','root-render.txt',
        'root-decision.json','root-meta.json','root-strategy.json','root-options.json','learning-menu.json','learning-changes.json','prefix-actions.txt','suffix-actions.txt','terminal.txt','initial.txt',
        'damage-inputs.jsonl','damage-checks.json','sequence-checks.json','queue-checks.json','reach-checks.json','decisions.json','cold-decisions.jsonl','tactic-audit.jsonl','opportunities.json','intervention.json','factor-events.json','reseed.json','root-roll.json','reseed.request.consumed',
        'graph-proof.txt','history.txt','legal-actions.txt','state-0.txt','state-1.txt','isolation.txt',
        'receipt.txt','suffix-terminal.txt','suffix-progress.txt','cold-only-complete.txt','accepted.txt','shadow-stages.txt','expected.json'))
    if p.name=='console.log' and 'bridge' not in parts:include=True
    if include and not any(x in ('bridge','bootstrap-bridge') for x in parts):
        files[str(rel)]=p
records=[];tmp=out.with_name(out.name+'.partial')
with tarfile.open(tmp,'x:gz',compresslevel=3) as tar:
    for name,p in sorted(files.items()):
        raw=p.read_bytes()
        if p.name in ('console.log','worker.log'):raw=raw[-128000:]
        m=tarfile.TarInfo(name);m.size=len(raw);m.mode=0o644
        tar.addfile(m,io.BytesIO(raw));records.append(dict(path=name,bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest()))
    raw=(json.dumps(dict(exit_code=rc,run=str(run),files=records,raw_retained=True),indent=1)+'\n').encode()
    m=tarfile.TarInfo('manifest.json');m.size=len(raw);tar.addfile(m,io.BytesIO(raw))
with tarfile.open(tmp,'r:gz') as f:
    for r in records:
        raw=f.extractfile(r['path']).read()
        if len(raw)!=r['bytes'] or hashlib.sha256(raw).hexdigest()!=r['sha256']:raise ValueError('archive mismatch')
tmp.rename(out)
print('SNAPSHOT001_ARCHIVE',out,len(records),'payloads',flush=True)
