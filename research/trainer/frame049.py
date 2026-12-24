#!/usr/bin/env python3
"""R14 native frame collection; keep R13 and R12 verification unchanged."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import struct
import tempfile
import zlib
import client049
from checkpoint049 import atomic, encoded

def need(ok,msg):
    if not ok:raise ValueError(msg)

def png_info(raw):
    need(raw.startswith(b'\x89PNG\r\n\x1a\n'),'PNG signature')
    off=8;size=None;image=False;ended=False
    while off<len(raw):
        need(off+12<=len(raw),'PNG truncated header')
        n=struct.unpack_from('>I',raw,off)[0]
        end=off+12+n
        need(end<=len(raw),'PNG truncated chunk')
        tag=raw[off+4:off+8];payload=raw[off+8:off+8+n]
        need(zlib.crc32(tag+payload)==struct.unpack_from('>I',raw,end-4)[0],'PNG CRC')
        if tag==b'IHDR':
            need(off==8 and n==13,'PNG IHDR')
            size=struct.unpack_from('>II',payload)
            need(0<size[0]<=16384 and 0<size[1]<=16384,'PNG dimensions')
        if tag==b'IDAT':image=True
        off=end
        if tag==b'IEND':
            need(n==0 and off==len(raw),'PNG end')
            ended=True;break
    need(size and image and ended,'incomplete PNG')
    return size

def audit(folder,checks):
    paths={p.name for p in folder.glob('frame-*.png')}
    need(paths=={f'frame-{i}.png' for i in range(1,len(checks)+1)},'frame coverage')
    rows=[]
    for i,check in enumerate(checks,1):
        p=folder/f'frame-{i}.png'
        need(p.is_file() and not p.is_symlink() and 0<p.stat().st_size<=64*1024**2,'frame size')
        raw=p.read_bytes()
        rows.append(dict(**check,file=p.name,sha256=hashlib.sha256(raw).hexdigest(),dimensions=png_info(raw),bytes=len(raw)))
    need(len({r['sha256'] for r in rows})>1,'all frames identical')
    return rows

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('root','bin','archive'):p.add_argument('--'+key,type=Path,required=True)
    a=p.parse_args()
    root=a.root.resolve();base=root/'castle-frame049';base.mkdir(exist_ok=True)
    session=Path(tempfile.mkdtemp(prefix='r14-',dir=base))
    prior=root/'castle-client049';previous=set(prior.iterdir()) if prior.exists() else set()
    report=dict(status='FAILED_OR_INTERRUPTED',training_labels=0,live_restore_verified=False,ui_rewind_verified=False)
    old=os.environ.get('VCMI_FRAME049_DIR')
    try:
        os.environ['VCMI_FRAME049_DIR']=str(session)
        print('FRAME049_SESSION',session,flush=True)
        need(client049.main()==0,'client control failed')
        created=set(prior.iterdir())-previous
        need(len(created)==1,'ambiguous client control')
        control=(created.pop()/'report.json').read_bytes()
        data=json.loads(control)
        need(data['status']=='CLIENT049_PASS' and data['human_decisions']==42,'client control receipt')
        rows=audit(session,data['checks'])
        need((session/'done').read_text().strip()==str(len(rows)),'last capture receipt')
        report.update(status='FRAME049_PASS',client_report_sha256=hashlib.sha256(control).hexdigest(),
                      binary_sha256=data['binary_sha256'],frames=len(rows),rows=rows,
                      unique_frames=len({r['sha256'] for r in rows}),total_bytes=sum(r['bytes'] for r in rows))
    except Exception as e:
        report['error']=repr(e);raise
    finally:
        if old is None:os.environ.pop('VCMI_FRAME049_DIR',None)
        else:os.environ['VCMI_FRAME049_DIR']=old
        atomic(session/'report.json',encoded(report))
        print('FRAME049_SUMMARY',session/'report.json',report['status'],flush=True)
    return 0
if __name__=='__main__':raise SystemExit(main())
