#!/usr/bin/env python3
"""Reusable native B13 branch adapter. No played alternative or future trajectory required."""
import argparse,os,sys,time
from pathlib import Path
from types import SimpleNamespace
import snapshot001_worker as W
import snapshot001 as S
import reseed_r1c as R
import continuation051 as C
from import_human041 import atomic,encoded,digest,need
from prepare_roots_r1b import load,sha
from tactic001 import outcome

POLICIES=('greedy005','greedy025')

def validate(contract,pkg,action,seed,policy):
    need(type(action) is int and type(seed) is int and 0<seed<2147483647,'invalid action or seed')
    need(policy in POLICIES,'unknown policy')
    src=pkg/'roots/root-0';m=load(src/'manifest.json')
    need(digest(encoded(S.package_inventory(pkg)))==contract['package_sha256'],'sealed package digest')
    need(m['root_request_sha256']==contract['root_request_sha256'] and m['step']==contract['step'],'root identity')
    need(m['root_side']==contract['root_side'],'root side')
    need(set(contract['native_actions'])==set(map(str,m['legal_ids'])),'exact legal map coverage')
    need(action in m['legal_ids'],'illegal root action')
    need(sha(src/'root-request.json')==m['root_request_sha256'],'root request digest')
    for k,v in m['files'].items():need(sha(src/k)==v['sha256'] and (src/k).stat().st_size==v['bytes'],'snapshot member '+k)
    for k,v in load(pkg/'histories.json').items():need(sha(pkg/'histories'/k)==v,'history member '+k)
    need(contract['first']['step']==1 and contract['first']['serial']==1,'bootstrap identity')
    return src,m

def execute(a,j):
    package=Path(j['package']);path=Path(j['contract']);contract=load(path)
    need(sha(path)==j['contract_sha256'],'contract digest')
    need(contract['id']==j['root_id'],'contract root ID')
    action,seed,policy=j['action'],j['seed'],j['policy']
    src,m=validate(contract,package,action,seed,policy)
    # Only the actual root observation and bootstrap trigger are needed. Never load a played alternative.
    rt=a.runtime;sys.path.insert(0,str(rt/'native-docs/research/039-native'))
    import play_native039 as P
    q=load(src/'root-request.json');text=(src/'root-render.txt').read_text()
    graph=__import__('json').loads(P.normalize(__import__('json').dumps(q['graph'],allow_nan=False).encode()))
    row=dict(side=q['side'],round=q['round'],values=q['values'],legal_ids=graph['active_action_ids'],
             action_types=q['action_types'],slots={k:P.cells(text,k) for k in P.ROWS})
    facts=P.scene(graph,row,P.board_rows(text),P.NAMES,set(row['legal_ids']))
    old=load(src/'root-decision.json')
    need(old['step']==m['step'] and old['request_sha256']==m['root_request_sha256'],'source decision identity')
    need(old['actor']==facts['actor'] and q['side']==m['root_side'] and q['serial']==m['root_serial'],'root actor')
    need(row['legal_ids']==m['legal_ids'] and row['action_types']==m['action_types'],'root legal menu')
    root=dict(old,chosen=action,action=facts['actions'][str(action)])
    # Seeded R1C checks exactly reference[0] and reference[step-1]; no future decisions supplied.
    reference=[None]*m['step'];reference[0]=contract['first'];reference[-1]=root
    plan=a.out/'campaign/plans/root-0';plan.mkdir(parents=True)
    (plan/'expected-actions.txt').write_text('ACTION '+contract['native_actions'][str(action)]+' valid=1\n')
    opts=SimpleNamespace(runtime=rt,weights=a.weights,package=package,roots=package/'roots',
        campaign=a.out/'campaign',run=a.out,id=0,seed=seed,action=action)
    margin_choose=C.choose
    R.C.choose=(lambda original,row,previous,z,tactical:original(row,previous,z,tactical)) if policy=='greedy005' else margin_choose
    started=time.monotonic()
    report=dict(status='FAILED',root_id=contract['id'],seed=seed,action=action,policy=policy,step=m['step'])
    try:
        z=W.adapted_cold()(opts,src,m,{},reference,package/'histories',{})
        need(z['status']=='PASS' and z['bootstrap_actions']==0 and z['prefix_omitted']==m['step']-1,'native restore proof')
        need(sha(a.out/'root-request.json')==m['root_request_sha256'],'restored observation digest')
        scores=outcome(z['terminal'],q)
        report.update(z,root_id=contract['id'],policy=policy,contract_sha256=j['contract_sha256'],
            snapshot_sha256=m['root_request_sha256'],action_semantics=root['action'],root_side=m['root_side'],
            **scores,wall_seconds=time.monotonic()-started)
        print('NATIVE_BRANCH_PASS',contract['id'],action,seed,policy,z['executed'],flush=True)
    except BaseException as e:report.update(error=repr(e));raise
    finally:atomic(a.out/'result.json',encoded(report))

def main():
    p=argparse.ArgumentParser()
    for k in ('runtime','weights','out','job'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args();W.clean();W.inputs(a);execute(a,load(a.job))
if __name__=='__main__':main()
