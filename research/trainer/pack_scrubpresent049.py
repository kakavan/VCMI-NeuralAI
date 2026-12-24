#!/usr/bin/env python3
"""Package compact evidence for this invocation only, even after failure."""
import argparse
import hashlib
from pathlib import Path
import tarfile
import re
import json
import io

def main():
    p=argparse.ArgumentParser();p.add_argument('root',type=Path);p.add_argument('log',type=Path);p.add_argument('output',type=Path);p.add_argument('--exit-code',type=int,required=True);a=p.parse_args()
    root=a.root.resolve();log=a.log.resolve();out=a.output.resolve()
    if not log.is_relative_to(root/'logs') or not out.is_relative_to(root/'archives') or out.exists():
        raise ValueError('evidence path')
    paths={log};sessions=set()
    tags={'PREVIEW049_SESSION':'castle-preview049','PREVIEW049_SUMMARY':'castle-preview049',
          'LIVE049_SESSION':'castle-live049','LIVE049_SUMMARY':'castle-live049',
          'CLIENT049_SUMMARY':'castle-client049','CHECKPOINT049_SUMMARY':'castle-checkpoint049','REPLAY042_SESSION':'castle-replay042'}
    for line in log.read_text(errors='replace').splitlines():
        fields=line.split()
        if len(fields)<2 or fields[0] not in tags:continue
        path=Path(fields[1]).resolve()
        if fields[0].endswith('SUMMARY'):path=path.parent
        base=root/tags[fields[0]]
        if path.parent==base and path.is_dir():sessions.add(path)
    for session in sessions:
        samples=set()
        if session.parent.name=='castle-preview049':
            report=session/'report.json'
            if report.is_file():
                try:samples=set(json.loads(report.read_bytes()).get('sample_frames',[]))
                except (ValueError,TypeError):pass
            if not samples:
                available=sorted((x for x in session.glob('frame-*.png') if re.fullmatch(r'frame-[0-9]+\.png',x.name)),key=lambda x:int(x.stem.split('-')[-1]))
                if available:samples={available[0].name,available[-1].name}
            if len(samples)>2:raise ValueError('sample frame limit')
        for path in session.rglob('*'):
            if path.is_symlink() or not path.is_file() or path.resolve()!=path:continue
            rel=path.relative_to(session)
            if path.stat().st_size>8*1024**2:continue
            if path.parent==session and path.name in samples and re.fullmatch(r'frame-[0-9]+\.png',path.name):
                paths.add(path)
            elif path.name=='report.json' or path.suffix=='.log':
                paths.add(path)
            elif session.parent.name in ('castle-live049','castle-preview049') and path.suffix=='.txt':
                paths.add(path)
            elif session.parent.name=='castle-client049' and path.name=='client-proof.txt':
                paths.add(path)
            elif session.parent.name=='castle-replay042' and (path.name in ('actions.txt','castle-initial.txt','B13.result','human-moves.txt')):
                paths.add(path)
            elif a.exit_code and session.parent.name=='castle-checkpoint049' and path.suffix=='.txt':
                paths.add(path)
    records=[]
    tmp=out.with_name(out.name+'.partial')
    with tarfile.open(tmp,'x:gz') as archive:
        for path in sorted(paths):
            data=path.read_bytes()
            name=str(path.relative_to(root))
            info=tarfile.TarInfo(name);info.size=len(data)
            archive.addfile(info,io.BytesIO(data))
            records.append(dict(path=name,bytes=len(data),sha256=hashlib.sha256(data).hexdigest()))
        raw=(json.dumps(dict(exit_code=a.exit_code,files=records,excluded='all PNG except up to two representative frames per preview session (each <=8 MiB), binary snapshots, models, binaries, full graphs; raw files retained locally'),indent=2)+'\n').encode()
        info=tarfile.TarInfo('manifest.json');info.size=len(raw);archive.addfile(info,io.BytesIO(raw))
    with tarfile.open(tmp,'r:gz') as archive:
        for record in records:
            if hashlib.sha256(archive.extractfile(record['path']).read()).hexdigest()!=record['sha256']:
                raise ValueError('archive hash mismatch')
    tmp.rename(out)
    print('SEND THIS FILE:',out,flush=True)
    print('Bytes:',out.stat().st_size,'SHA256:',hashlib.sha256(out.read_bytes()).hexdigest(),flush=True)
if __name__=='__main__':main()
