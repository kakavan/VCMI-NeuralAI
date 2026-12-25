#!/usr/bin/env python3
"""Reuse the approved Gym R2 root reseed adapter; change only the suffix policy."""
import hashlib
import os
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'053-gym-reseed'))
from castle_reseed import transform

def source(path):
    raw=Path(path).read_bytes()
    if hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()!='448f9671a80ff94581ac25dc74941b04e3c53163':
        raise ValueError('recorded worker pin')
    s=transform(raw.decode())
    anchor='                    action,explore,guard,guide=decision(row,rows,a.seed,scores)'
    if s.count(anchor)!=1:raise ValueError('suffix policy anchor')
    replacement=anchor+'''
                    # Prefix, root observation and forced root action retain the recorded policy.
                    # Only later decisions use the declared deterministic continuation.
                    if reference is not None and row["turn"]>a.turn:
                        policy=os.environ["TACTIC002_POLICY"]
                        require(policy in ("greedy005","greedy025"),"suffix policy")
                        if not guard:
                            margin=.005 if policy=="greedy005" else .025
                            best=max(float(v[8]) for v in scores)
                            pool=[i for i in range(len(ids)) if best-float(scores[i][8])<=margin]
                            action=ids[min(pool,key=lambda i:(float(scores[i][9]),ids[i]))]
                            explore=False;guide=None'''
    s=s.replace(anchor,replacement,1)
    point='                    rows.append(row)'
    if s.count(point)!=1:raise ValueError('actor log anchor')
    s=s.replace(point,point+'''
                    # Supplemental evidence, not policy input. A renderer alias failure
                    # invalidates only this diagnostic, never creates a training label.
                    if reference is not None:
                        try:
                            from castle_context011 import decode_board
                            _, alias=decode_board(board_rows(text))
                            alias_record={"turn":row["turn"],"actor":list(alias)}
                        except Exception as exc:
                            alias_record={"turn":row["turn"],"error":repr(exc)}
                        with (out/"actor-alias.jsonl").open("a") as f:
                            f.write(json.dumps(alias_record)+"\\n")
''',1)
    return compile(s,str(path),'exec')

if __name__=='__main__':
    p=Path(os.environ['TACTIC002_ORIGINAL']).resolve()
    sys.path.insert(0,str(p.parent))
    exec(source(p),{'__name__':'__main__','__file__':str(p)})
