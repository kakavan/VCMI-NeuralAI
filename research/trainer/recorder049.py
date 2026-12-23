#!/usr/bin/env python3
"""Route legacy server/lib training log readers in the private checkpoint build.
Reject unknown uses rather than silently missing a writer. Client untouched.
"""
import argparse
from pathlib import Path
import re

TOKEN='VCMI_TRAIN_LOG'
GETTER='std::getenv("VCMI_TRAIN_LOG")'
DECL='DLL_LINKAGE const char * checkpoint049TrainingLog();'
ANCHOR=re.compile(r'(?m)^#include\s+"StdInc\.h"[ \t]*\n')

def validate(s):
    if s.count(TOKEN)!=s.count(GETTER) or not s.count(GETTER):
        raise ValueError('unsupported training log use')
    if len(ANCHOR.findall(s))!=1 or DECL in s:
        raise ValueError('recorder declaration anchor mismatch')

def route(s):
    validate(s)
    return ANCHOR.sub(lambda m:m.group(0)+'\n'+DECL+'\n',s,count=1).replace(GETTER,'checkpoint049TrainingLog()')

def inventory(src):
    files=[]
    for base in ('server','lib'):
        for p in sorted((src/base).rglob('*')):
            if not p.is_file() or p.suffix not in ('.cpp','.h','.hpp','.cc','.inl'):continue
            s=p.read_text()
            if TOKEN not in s:continue
            if p.is_symlink() or p.suffix!='.cpp':raise ValueError('unsupported recorder path '+str(p))
            try:validate(s)
            except ValueError as e:raise ValueError(str(p)+': '+str(e)) from e
            files.append(str(p.relative_to(src)))
    if 'server/battles/BattleActionProcessor.cpp' not in files:raise ValueError('missing known ACTION recorder')
    return files

def main():
    p=argparse.ArgumentParser()
    p.add_argument('src',type=Path);p.add_argument('--stage',type=Path)
    a=p.parse_args()
    files=inventory(a.src)
    if a.stage is None:
        print('\n'.join(files))
        return
    for name in files:
        dest=a.stage/name
        # Apply on top of existing checkpoint patch if overlapping.
        raw=(dest if dest.exists() else a.src/name).read_text()
        # BattleInfo.cpp contains the new fallback getter; route only the
        # original source before appending that experimental implementation.
        if name=='lib/battle/BattleInfo.cpp' and dest.exists():
            raise ValueError('unexpected overlap with facade implementation')
        data=route(raw)
        dest.parent.mkdir(parents=True,exist_ok=True)
        dest.write_text(data)
        print('CHECKPOINT049_ROUTED',name,flush=True)
if __name__=='__main__':main()
