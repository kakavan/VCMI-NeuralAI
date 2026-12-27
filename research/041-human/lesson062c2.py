#!/usr/bin/env python3
"""LESSON062C2: early WAIT and late raid pilot, six sealed first-round roots."""
import argparse,concurrent.futures as cf,os,shutil,subprocess,sys,time,statistics
from pathlib import Path
import snapshot061 as T
import snapshot001 as S
import snapshot001_worker as W
import night056 as N
from snapshot061_state import pack_state,restore_state
from ranged002_worker import lines
from import_human041 import atomic,encoded,digest,need
from prepare_roots_r1b import load,sha
HERE=Path(__file__).resolve().parent
PRIOR='879204ba63274090eff56664d2034409545c40ecaccd4749bec04d71361263dc'
SEEDS=tuple(range(1001401,1001409))
ROOT_SPECS=(('base-safe',2),('ranged-safe',2),('safe-team',16),('team-safe',16),('safe-safe',15),('ranged-safe',16))
def save(p,z):atomic(p,encoded(z))
def select_actions(facts,ids,baseline,d,home):
    from ranged001_policy import stack_map,gap
    s=stack_map(facts);actor=s[facts['actor']];side=int(actor['id'][0])
    actions=facts['actions'];need(actions[str(baseline)]['type'] in (0,3),'original wait or raid')
    out=[dict(action=baseline,role='original')]
    def add(pool,role,key):
        used={x['action'] for x in out};pool=[i for i in pool if i not in used]
        if pool:out.append(dict(action=min(pool,key=key),role=role))
    def kind(i):return actions[str(i)]['type']
    def dest(i):return actions[str(i)]['end_hexes']
    slower=[v for k,v in s.items() if int(k[0])!=side and v['Speed']<actor['Speed']]
    def margin(i):
        # Static distance proxy, not guaranteed safety/reach in later turns.
        return min((gap(dest(i),v['hexes'],d)-v['Speed']-1 for v in slower),default=100)
    add([i for i in ids if kind(i)==0],'wait',lambda i:i)
    add([i for i in ids if kind(i)==1],'defend',lambda i:i)
    add([i for i in ids if kind(i)==2 and dest(i)],'support_move',
        lambda i:(-margin(i),gap(dest(i),home,d),i))
    for sl in ('1','4'):
        add([i for i in ids if kind(i)==3 and dest(i) and actions[str(i)]['target']==f'{1-side}:{sl}'],'raid_shooter_'+sl,
            lambda i:(-margin(i),gap(dest(i),home,d),i))
    add([i for i in ids if kind(i)==3 and dest(i) and actions[str(i)]['target'].split(':')[1] not in ('1','4')],'other_melee',
        lambda i:(-margin(i),gap(dest(i),home,d),i))
    return out
def prepare(a):
    import json
    from ranged002_worker import geometry
    from ranged002_state import category
    sys.path.insert(0,str(a.runtime/'native-docs/research/039-native'))
    import play_native039 as P
    need(sha(a.previous/'report.json')==PRIOR,'SNAPSHOT061 source pin')
    r=load(a.previous/'report.json')
    need(r['status']=='SNAPSHOT061_PASS' and r['full_suffix_parity'] and len(r['roots'])==12,'source completed')
    roots=[];controls=[];jobs=[];dest=a.out/'roots';dest.mkdir()
    sources={x['name']:x for x in r['discoveries']}
    def capture(spec):
        name,step=spec;old=sources[name];ref0=a.previous/'discovery'/name
        need(sha(ref0/'result.json')==old['result_sha256'],'source result')
        need(sha(ref0/'tactic-audit.jsonl')==old['result']['audit_sha256'],'source trace')
        note=lines(ref0/'tactic-audit.jsonl')[step-1]
        need(note['step']==step and note['round']==1 and note['actor'].endswith(':6') and category(note) in ('wait','raid','secondary'),'predeclared root')
        need(all(y is None for y in note['plan_before'].values()) and all(y is None for y in note['plan_after'].values()),'no plan')
        rid=f'{name}-d{step:03d}';folder=dest/rid;folder.mkdir()
        att,dfn=name.split('-');j=T.common(att,dfn)
        ref=folder/'base';b=T.launch(a,ref,dict(j,mode='capture',step=step,reference=str(ref0)))
        need(all(b[k]==old['result'][k] for k in ('decision_sha256','native_sha256','terminal','decisions','audit_sha256')),'source capture parity')
        pkg=folder/'package';m=S.package(ref,pkg)
        v=pack_state([att,dfn],j['enabled'],note);restore_state(v);save(pkg/'policy-state.json',v)
        graph=folder/'graph';T.launch(a,graph,dict(j,mode='graph',step=step,reference=str(ref),package=str(pkg/'roots/root-0')))
        S.attach_histories(pkg,graph,m)
        pin=digest(encoded(S.package_inventory(pkg)));state_sha=sha(pkg/'policy-state.json')
        return dict(id=rid,source=name,step=step,folder=folder,ref=ref,pkg=pkg,pin=pin,state_sha=state_sha)
    with cf.ThreadPoolExecutor(max_workers=min(a.workers,len(ROOT_SPECS))) as pool:
        futures=[pool.submit(capture,spec) for spec in ROOT_SPECS]
        captured=[f.result() for f in futures]
    for x in captured:
        folder=x['folder'];pkg=x['pkg'];ref=x['ref']
        v=load(pkg/'policy-state.json')
        need(sha(pkg/'policy-state.json')==x['state_sha'],'policy pin')
        base=pkg/'roots/root-0';m=load(base/'manifest.json');natural=load(base/'root-decision.json')
        note=lines(ref/'tactic-audit.jsonl')[v['step']-1]
        need(note['chosen']==natural['chosen'] and digest(encoded(note))==v['reference_note_sha256'],'reference root')
        q=load(base/'root-request.json');text=(base/'root-render.txt').read_text()
        graph=json.loads(P.normalize(json.dumps(q['graph'],allow_nan=False).encode()))
        row=dict(side=q['side'],round=q['round'],values=q['values'],legal_ids=graph['active_action_ids'],
             action_types=q['action_types'],slots={k:P.cells(text,k) for k in P.ROWS})
        facts=P.scene(graph,row,P.board_rows(text),P.NAMES,set(row['legal_ids']))
        need(row['legal_ids']==m['legal_ids'] and row['action_types']==m['action_types'] and facts['actor']==v['actor'],'root menu')
        mem=v['tactic_memory'][str(v['side'])]
        home=mem.get('homes',{}).get(v['actor']) or mem.get('home')
        need(bool(home),'return home')
        baseline=natural['chosen'];options=select_actions(facts,m['legal_ids'],baseline,geometry(graph),home)
        need(len(options)>=2,'no supported alternatives')
        menu=[o['action'] for o in options]
        native={}
        for line in (folder/'graph/graph-proof/legal-actions.txt').read_text().splitlines():
            aid,cmd=line.split(' ',1);need(aid not in native,'duplicate native action');native[aid]=cmd
        need(set(native)==set(map(str,m['legal_ids'])),'native map')
        path=folder/'contract.json'
        save(path,dict(id=x['id'],package_sha256=x['pin'],root_request_sha256=m['root_request_sha256'],
            step=m['step'],root_side=m['root_side'],first=load(ref/'decisions.json')[0],native_actions=native))
        root=dict(id=x['id'],source=x['source'],step=v['step'],package=str(pkg),contract=str(path),
            package_sha256=x['pin'],state_sha256=x['state_sha'],contract_sha256=sha(path),
            root_request_sha256=m['root_request_sha256'],baseline=baseline,menu=menu,options=options,
            actor=v['actor'],side=v['side'],round=v['round'],attacker=v['names'][0],defender=v['names'][1],enabled=v['enabled'])
        roots.append(root)
        common={k:root[k] for k in ('step','package','package_sha256','state_sha256','baseline','attacker','defender','enabled','root_request_sha256','contract','contract_sha256')}
        def job(seed,aid,repeat=0):
            return dict(common,root_id=root['id'],seed=seed,action=aid,policy='greedy005',repeat=repeat)
        controls.append(dict(job=dict(common,mode='cold',seed=0,variant='base',root_id=x['id'],reference=str(ref))))
        for seed in SEEDS:
            for aid in menu:jobs.append(job(seed,aid))
        for aid in (baseline,menu[1]):jobs.append(job(SEEDS[0],aid,1))
    need(len(roots)==len(ROOT_SPECS),'root coverage')
    save(a.out/'roots.json',roots);save(a.out/'source-plan.json',controls);save(a.out/'plan.json',jobs)
    return roots,controls,jobs
def launch(a,j):
    N.resource(a)
    out=a.out/'branches'/f"{j['root_id']}-a{j['action']}-s{j['seed']}-r{j['repeat']}"
    out.mkdir(parents=True,exist_ok=False);save(out/'job.json',j)
    cmd=['bwrap','--die-with-parent','--unshare-pid','--unshare-net','--ro-bind','/','/','--dev','/dev','--proc','/proc','--tmpfs','/tmp','--bind',str(out),str(out),'--',sys.executable,'-u',str(HERE/'lesson062c2_worker.py')]
    for k,v in (('runtime',a.runtime),('weights',a.weights),('out',out),('job',out/'job.json')):cmd+=['--'+k,str(v)]
    with (out/'worker.log').open('wb') as log:
        proc=subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,timeout=1400)
    need(proc.returncode==0,'branch failure '+str(out))
    z=load(out/'result.json');need(z['status']=='PASS' and all(z[k]==j[k] for k in ('root_id','action','seed','contract_sha256','package_sha256','state_sha256')),'branch identity')
    need(z['bootstrap_actions']==0 and z['prefix_omitted']==j['step']-1 and z['snapshot_sha256']==j['root_request_sha256'],'restore identity')
    return dict(z,repeat=j['repeat'],lane=str(out),result_sha256=sha(out/'result.json'))
def summarize(roots,rows):
    idx={(z['root_id'],z['action'],z['seed'],z['repeat']):z for z in rows};need(len(idx)==len(rows),'duplicate branch')
    comparisons=[]
    for r in roots:
        for seed in SEEDS:
            block=[idx[r['id'],aid,seed,0] for aid in r['menu']]
            need(len({z['pre_action_rng'] for z in block})==1,'paired root RNG')
        for aid in r['menu']:
            if aid==r['baseline']:continue
            pairs=[]
            for seed in SEEDS:
                b=idx[r['id'],r['baseline'],seed,0];v=idx[r['id'],aid,seed,0]
                pairs.append(dict(seed=seed,own_loss_delta_pp=100*(v['own_loss']-b['own_loss']),
                    enemy_loss_delta_pp=100*(v['enemy_loss']-b['enemy_loss']),win_delta=v['win']-b['win']))
            keys=('own_loss_delta_pp','enemy_loss_delta_pp','win_delta')
            comparisons.append(dict(root_id=r['id'],source=r['source'],action=aid,baseline=r['baseline'],
                pairs=pairs,mean={k:statistics.mean(x[k] for x in pairs) for k in keys},
                pareto_better=sum(x['own_loss_delta_pp']<=0 and x['enemy_loss_delta_pp']>=0 and x['win_delta']>=0 and any(x[k]!=0 for k in keys) for x in pairs),
                pareto_worse=sum(x['own_loss_delta_pp']>=0 and x['enemy_loss_delta_pp']<=0 and x['win_delta']<=0 and any(x[k]!=0 for k in keys) for x in pairs)))
    reps=[z for z in rows if z['repeat']==1];need(len(reps)==2*len(roots),'repeat coverage')
    for z in reps:
        b=idx[z['root_id'],z['action'],z['seed'],0]
        need(all(z[k]==b[k] for k in (*N.SAME,'reseed','roll','audit_sha256','intervention_sha256')),'seeded repeat parity')
    return comparisons
def main():
    p=argparse.ArgumentParser()
    for k in ('runtime','weights','previous','out'):p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--workers',type=int,default=12);a=p.parse_args()
    need(1<=a.workers<=min(12,len(os.sched_getaffinity(0))),'worker limit')
    a.out.mkdir(parents=True,exist_ok=False);atomic(a.out/'code-ref.txt',subprocess.check_output(['git','-C',str(HERE),'rev-parse','HEAD']))
    start=time.monotonic();report=dict(status='FAILED_OR_PARTIAL',stage='preflight',training=False,promotion=False,training_labels=0,errors=[],branches=[])
    def checkpoint(stage):
        report.update(stage=stage,wall_seconds=time.monotonic()-start);save(a.out/'report.json',report)
    checkpoint('preflight')
    try:
        N.resource(a);W.inputs(a);W.adapted_cold()
        roots,controls,jobs=prepare(a);report['planned']=len(jobs);report['controls']=[];checkpoint('controls')
        with cf.ThreadPoolExecutor(max_workers=a.workers) as pool:
            pending={pool.submit(T.launch,a,a.out/'controls'/c['job']['root_id'],c['job']):c for c in controls}
            for f in cf.as_completed(pending):
                c=pending[f];z=f.result()
                need(z['full_tactic_plan_parity'] and z['bootstrap_actions']==0 and z['prefix_omitted']==c['job']['step']-1 and z['snapshot_sha256']==c['job']['root_request_sha256'],'unseeded original suffix control divergence')
                report['controls'].append(z);checkpoint('controls')
                print('LESSON062C2_CONTROL',len(report['controls']),'/',len(controls),flush=True)
        need(len(report['controls'])==len(ROOT_SPECS),'controls complete')
        checkpoint('branches')
        with cf.ThreadPoolExecutor(max_workers=a.workers) as pool:
            it=iter(jobs);pending={};stop=False
            def submit():
                try:j=next(it)
                except StopIteration:return
                pending[pool.submit(launch,a,j)]=j
            for _ in range(a.workers):submit()
            while pending:
                done,_=cf.wait(pending,return_when=cf.FIRST_COMPLETED)
                for f in done:
                    j=pending.pop(f)
                    try:report['branches'].append(f.result())
                    except Exception as e:report['errors'].append(dict(job=j,error=repr(e)));stop=True
                try:N.resource(a)
                except Exception as e:report['stop_reason']=repr(e);stop=True
                checkpoint('branches')
                print('LESSON062C2_PROGRESS',len(report['branches']),'/',len(jobs),'errors',len(report['errors']),flush=True)
                if not stop:
                    for _ in done:submit()
        need(len(report['branches'])==len(jobs) and not report['errors'],'incomplete branches')
        rows=report['branches'];pairs=summarize(roots,rows);save(a.out/'paired-summary.json',pairs)
        for r in roots:need(digest(encoded(S.package_inventory(Path(r['package']))))==r['package_sha256'],'input package changed')
        kinds=sorted({z['actual_kind'] for z in rows if z['intervention'] and z['repeat']==0})
        report.update(status='LESSON062C2_COMPLETE',roots=len(roots),unique_branches=len(rows)-2*len(roots),repeats=2*len(roots),
            comparisons=len(pairs),executed=sum(z['executed'] for z in rows),
            tested_alternative_kinds=kinds,all_four_kinds_covered=kinds==[0,1,2,3],
            scope='six first-round archangel WAIT/raid roots; fixed continuations; exploratory only; no seeded source capture or training labels')
        checkpoint('complete');return 0
    except BaseException as e:report['error']=repr(e);checkpoint('partial');raise
if __name__=='__main__':sys.exit(main())
