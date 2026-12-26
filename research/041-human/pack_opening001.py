#!/usr/bin/env python3
"""Compact report, capture evidence and branch receipts. Raw trajectories retained on server."""
import hashlib,io,json,sys,tarfile
from pathlib import Path
run,log,out=map(Path,sys.argv[1:4]);rc=int(sys.argv[4])
files={}
if log.is_file():files['launch.log']=log
for p in run.glob('*.json'):files[p.name]=p
for p in run.glob('plans/*.json'):files[str(p.relative_to(run))]=p
for lane in (run/'battles').glob('*'):
    if not lane.is_dir():continue
    for name in ('lifecycle.json','battle/result.json','battle/reseed.json','battle/root-roll.json','battle/round-limit.json'):
        p=lane/name
        if p.is_file():files[str(p.relative_to(run))]=p
    if lane.name.startswith('capture-'):
        for name in ('battle/opening-root.json','battle/opening-render.txt','battle/decisions.jsonl'):
            p=lane/name
            if p.is_file():files[str(p.relative_to(run))]=p
    if not (lane/'lifecycle.json').exists() and (lane/'process.log').is_file():
        files[str((lane/'process.log').relative_to(run))]=lane/'process.log'
for lane in run.glob('native-step*'):
    for name in ('native-result.json','root-request.json','root-render.txt','prefix-actions.txt','root-decision.json','worker.log'):
        p=lane/name
        if p.is_file():files[str(p.relative_to(run))]=p
    for p in lane.glob('snapshots/*/*.txt'):
        if p.is_file():files[str(p.relative_to(run))]=p
tmp=out.with_name(out.name+'.partial')
records=[]
with tarfile.open(tmp,'x:gz',compresslevel=3) as tar:
    for name,p in sorted(files.items()):
        raw=p.read_bytes()
        if p.name in ('process.log','worker.log'):raw=raw[-64000:]
        m=tarfile.TarInfo(name);m.size=len(raw);m.mode=0o644
        tar.addfile(m,io.BytesIO(raw));records.append(dict(path=name,bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest()))
    raw=(json.dumps(dict(exit_code=rc,run=str(run),files=records,raw_retained=True),indent=1)+'\n').encode()
    m=tarfile.TarInfo('manifest.json');m.size=len(raw);tar.addfile(m,io.BytesIO(raw))
with tarfile.open(tmp,'r:gz') as f:
    for r in records:
        if hashlib.sha256(f.extractfile(r['path']).read()).hexdigest()!=r['sha256']:raise ValueError('archive mismatch')
tmp.rename(out)
print('OPENING001_ARCHIVE',out,len(records),'payloads',flush=True)
