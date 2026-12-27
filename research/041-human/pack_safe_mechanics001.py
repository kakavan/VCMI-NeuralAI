#!/usr/bin/env python3
"""Compact review bundle; all raw lanes retained locally. Verify every included byte."""
import hashlib,io,json,sys,tarfile
from pathlib import Path
run,log,out=map(Path,sys.argv[1:4]);rc=int(sys.argv[4])
files={}
if log.is_file():files['launch.log']=log
for p in run.glob('*.json'):files[p.name]=p
if (run/'code-ref.txt').is_file():files['code-ref.txt']=run/'code-ref.txt'
for p in run.rglob('job.json'):
    lane=p.parent
    if 'quarantine' in lane.relative_to(run).parts:continue
    for n in ('job.json','result.json','receipt-night056.json'):
        f=lane/n
        if f.is_file():files[str(f.relative_to(run))]=f
    j=json.loads(p.read_bytes())
    # One complete lane per cell, all regressions and failed lanes.
    if j.get('capture') or (lane/'mechanics').is_dir() or (j.get('phase')=='fresh' and j.get('defender')=='team' and j.get('attacker') in ('ranged','safe','mech')) or not (lane/'receipt-night056.json').exists():
        for f in lane.rglob('*'):
            if not f.is_file():continue
            rel=f.relative_to(lane)
            if any(k in ('bridge','bootstrap-bridge') for k in rel.parts):continue
            if 'captures' in rel.parts or 'mechanics' in rel.parts or f.name in ('worker.log','root-request.json','root-render.txt','cold-decisions.jsonl','tactic-audit.jsonl','opportunities.json','reseed.json','root-roll.json','reseed.request.consumed','suffix-actions.txt','suffix-terminal.txt','isolation.txt','receipt.txt','cold-only-complete.txt','suffix-progress.txt','accepted.txt'):
                files[str(f.relative_to(run))]=f
# Include failed previous attempts' log/job/result only, preserve full raw quarantine.
for p in (run/'quarantine').rglob('*'):
    if p.is_file() and p.name in ('worker.log','job.json','result.json'):files[str(p.relative_to(run))]=p
records=[];tmp=out.with_name(out.name+'.partial')
with tarfile.open(tmp,'x:gz',compresslevel=3) as t:
    for name,p in sorted(files.items()):
        raw=p.read_bytes()
        if p.name=='worker.log':raw=raw[-128000:]
        info=tarfile.TarInfo(name);info.size=len(raw);info.mode=0o644;t.addfile(info,io.BytesIO(raw))
        records.append(dict(path=name,bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest()))
    raw=json.dumps(dict(exit_code=rc,run=str(run),files=records,raw_retained=True,scope='compact review; all non-sample decision/native traces retained on server'),indent=1).encode()
    info=tarfile.TarInfo('manifest.json');info.size=len(raw);t.addfile(info,io.BytesIO(raw))
with tarfile.open(tmp,'r:gz') as t:
    for r in records:
        raw=t.extractfile(r['path']).read()
        if len(raw)!=r['bytes'] or hashlib.sha256(raw).hexdigest()!=r['sha256']:raise ValueError('archive mismatch')
tmp.rename(out);print('NIGHT056_ARCHIVE',out,len(records),flush=True)
