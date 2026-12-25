#!/usr/bin/env python3
"""Compact nightly evidence; retain all raw data in the original run."""
import hashlib,io,json,sys,tarfile
from pathlib import Path
run,log,out=map(Path,sys.argv[1:4]);rc=int(sys.argv[4])
files={}
if log.is_file():files['launch.log']=log
for p in run.glob('*'):
    if p.is_file() and p.suffix in ('.json','.md','.log'):files[p.name]=p
for p in run.glob('*/*/weights.json'):files[str(p.relative_to(run))]=p
for p in run.glob('*/*/new-experience.npz'):files[str(p.relative_to(run))]=p
for d in ('holdout-tactic003','rule-confirm'):
    for name in ('report.json','manifest.json','rule.json'):
        p=run/d/name
        if p.is_file():files[str(p.relative_to(run))]=p
for d in (run/'battles',run/'holdout-tactic003/battles',run/'rule-confirm/battles'):
    for lane in d.glob('*'):
        if not lane.is_dir():continue
        for name in ('lifecycle.json','battle/result.json','battle/reseed.json','battle/root-roll.json','battle/round-limit.json'):
            p=lane/name
            if p.is_file():files[str(p.relative_to(run))]=p
        if not (lane/'lifecycle.json').exists():
            p=lane/'process.log'
            if p.is_file():files[str(p.relative_to(run))]=p
tmp=out.with_name(out.name+'.partial')
records=[]
with tarfile.open(tmp,'x:gz',compresslevel=3) as tar:
    for name,p in sorted(files.items()):
        raw=p.read_bytes()
        if p.name=='process.log':raw=raw[-32000:]
        if p.name=='qwen-server.log' and len(raw)>8*1024**2:raw=raw[-8*1024**2:]
        m=tarfile.TarInfo(name);m.size=len(raw);m.mode=0o644
        tar.addfile(m,io.BytesIO(raw))
        records.append(dict(path=name,bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest()))
    raw=(json.dumps(dict(exit_code=rc,run=str(run),files=records,raw_retained=True),indent=1)+'\n').encode()
    m=tarfile.TarInfo('manifest.json');m.size=len(raw);tar.addfile(m,io.BytesIO(raw))
with tarfile.open(tmp,'r:gz') as tar:
    for r in records:
        need=hashlib.sha256(tar.extractfile(r['path']).read()).hexdigest()==r['sha256']
        if not need:raise ValueError('archive hash mismatch '+r['path'])
tmp.rename(out)
print('TACTIC003_ARCHIVE',out,len(records),'payloads',flush=True)
