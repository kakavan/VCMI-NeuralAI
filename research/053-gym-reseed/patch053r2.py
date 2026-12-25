#!/usr/bin/env python3
"""Upgrade only the known private R1 source tree; no edits to working Gym."""
import argparse,hashlib,json,subprocess
from pathlib import Path
HERE=Path(__file__).resolve().parent
LAB_NAME='vcmi-gym053-20261225-153210-219748'
def git(vc,*args):return subprocess.check_output(['git','-C',str(vc),*args])
def blob(b):return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
def apply(raw,item):
    s=raw.decode()
    for old,new in item['edits']:
        if s.count(old)!=1:raise ValueError('anchor '+old[:100])
        s=s.replace(old,new,1)
    return s.encode()
def main():
    p=argparse.ArgumentParser();p.add_argument('vc',type=Path);p.add_argument('--check',action='store_true');a=p.parse_args()
    vc=a.vc.resolve()
    if vc.name!='vcmi' or vc.parent.name!='src' or vc.parent.parent.name!=LAB_NAME:raise ValueError('not the known private lab')
    if git(vc,'rev-parse','HEAD').decode().strip()!='d5b2e438f2096acf8d9a23002c5e41459c1419ad':raise ValueError('upstream pin')
    r1=json.loads((HERE/'edits053.json').read_text());r2=json.loads((HERE/'edits053r2.json').read_text())
    allowed=set(r1)|set(r2)
    if not set(git(vc,'diff','--name-only','HEAD').decode().splitlines())<=allowed:raise ValueError('unexpected tracked change')
    out={}
    for rel in sorted(allowed):
        path=vc/rel
        if path.resolve()!=path:raise ValueError('source symlink '+rel)
        original=git(vc,'show','HEAD:'+rel)
        if any(blob(original)!=x[rel]['git_blob'] for x in (r1,r2) if rel in x):raise ValueError('source pin '+rel)
        before=apply(original,r1[rel]) if rel in r1 else original
        after=apply(before,r2[rel]) if rel in r2 else before
        actual=path.read_bytes()
        if actual not in (before,after):raise ValueError('unexpected private source '+rel)
        if actual!=after:out[path]=after
        print('RESEED053_R2_SOURCE',rel,hashlib.sha256(after).hexdigest())
    if not a.check:
        for path,after in out.items():path.write_bytes(after)
    print('RESEED053_R2_CHANGED',len(out))
if __name__=='__main__':main()
