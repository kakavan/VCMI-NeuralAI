#!/usr/bin/env python3
"""Small review bundle: tables, plans, per-battle job/result. Traces stay on the server."""
import io,sys,tarfile
from pathlib import Path
run,log,out=map(Path,sys.argv[1:4])
files={}
if log.is_file():files['launch.log']=log
if run.is_dir():
    for p in run.rglob('*'):
        if not p.is_file():continue
        rel=p.relative_to(run)
        if len(rel.parts)==1 or p.name in ('job.json','result.json','receipt-night056.json','worker.log'):
            files[str(rel)]=p
tmp=out.with_name(out.name+'.partial')
with tarfile.open(tmp,'x:gz',compresslevel=6) as t:
    for name,p in sorted(files.items()):
        raw=p.read_bytes()
        if p.name=='worker.log':raw=raw[-32000:]
        info=tarfile.TarInfo(name);info.size=len(raw);info.mode=0o644
        t.addfile(info,io.BytesIO(raw))
tmp.rename(out);print('SCOREBOARD_ARCHIVE',out,len(files),flush=True)
