#!/usr/bin/env python3
import argparse,hashlib,json
from pathlib import Path
def main():
    p=argparse.ArgumentParser();p.add_argument('vc',type=Path);p.add_argument('--check',action='store_true');a=p.parse_args()
    vc=a.vc.resolve()
    if vc.name!='vcmi' or vc.parent.name!='src' or not vc.parent.parent.name.startswith('vcmi-gym053-'):raise ValueError('not private Gym053')
    spec=json.loads(Path(__file__).with_name('edits053.json').read_text())
    output={}
    for rel,item in spec.items():
        path=vc/rel
        if path.resolve()!=path:raise ValueError('source symlink '+rel)
        data=path.read_bytes()
        if hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()!=item['git_blob']:raise ValueError('source pin '+rel)
        s=data.decode()
        for old,new in item['edits']:
            if s.count(old)!=1:raise ValueError('anchor '+rel)
            s=s.replace(old,new,1)
        output[path]=s.encode()
    for path,data in output.items():
        if not a.check:path.write_bytes(data)
        print('RESEED053_SOURCE',path.name,hashlib.sha256(data).hexdigest())
if __name__=='__main__':main()
