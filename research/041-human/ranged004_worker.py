#!/usr/bin/env python3
"""RANGED004 battle: the RANGED001 cold continuation with a tactic on each side."""
import argparse,json
from pathlib import Path
import snapshot001_worker as W
import native_branch003 as N
import ranged001_worker as RW
from ranged004_pair import Pair
from import_human041 import atomic,encoded,need
from prepare_roots_r1b import load,sha

def main():
    p=argparse.ArgumentParser()
    for k in ('runtime','weights','out','job'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args();W.clean();W.inputs(a);j=load(a.job)
    W.adapted_cold=RW.adapt(Pair(j['attacker'],j['defender']))
    N.execute(a,j)
    path=a.out/'result.json';z=load(path)
    try:
        notes=[json.loads(l) for l in (a.out/'tactic-audit.jsonl').read_text().splitlines()]
        records=[json.loads(l) for l in (a.out/'cold-decisions.jsonl').read_text().splitlines()]
        need(len(notes)==len(records)==z['executed'],'strategy trace coverage')
        for n,r in zip(notes,records):
            need(all(n[k]==r[k] for k in ('step','side','serial','chosen','actor','round','values','request_sha256','action')),'strategy/actual trace mismatch')
            if n['policy']=='base':need(n['chosen']==n['baseline'],'base side changed')
        q=load(Path(j['package'])/'roots/root-0/root-request.json')
        per={str(s):RW.metrics(z,notes,q,s) for s in (0,1)}
        need(abs(per['0']['own_loss']-z['own_loss'])<1e-12 and abs(per['0']['enemy_loss']-z['enemy_loss'])<1e-12,'outcome orientation')
        z.update(attacker=j['attacker'],defender=j['defender'],metrics=per,audit_sha256=sha(a.out/'tactic-audit.jsonl'))
        atomic(path,encoded(z))
    except BaseException as e:
        z.update(status='FAILED',error=repr(e));atomic(path,encoded(z));raise
if __name__=='__main__':main()
