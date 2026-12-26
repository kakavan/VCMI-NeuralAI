#!/usr/bin/env python3
"""RANGED003: all same-target melee footprints and actual alternative opponent replies."""
import argparse,concurrent.futures as cf,os,subprocess,sys,time
from pathlib import Path
import snapshot001 as S
import snapshot001_worker as W
from ranged003_study import same_target_ids
from import_human041 import atomic,encoded,digest,need
from prepare_roots_r1b import load,sha
HERE=Path(__file__).resolve().parent
PRIOR='18797c4e48bb14a7951c14a8527ada4b88ff5803d0b8864d128c7d3c61219cd9'
SEEDS=tuple(range(992101,992105))
MENUS={'R02':[1068,1069,1073,1074,1075],'R04':[1078,1079,1080,1081],
       'R05':[1184,1186,1187,1191,1195,1197,1198],'R07':[913,914,915,916],
       'R09':[1161,1162,1163,1167,1168],'R10':[1029,1030],
       'R11':[973,974,975,976],'R12':[981,982,983,984,985]}
def save(p,z):atomic(p,encoded(z))
def prepare(a):
    need(sha(a.approved/'report.json')==PRIOR,'approved RANGED002 report')
    report=load(a.approved/'report.json')
    need(report['status']=='RANGED002_PASS' and len(report['roots'])==13 and len(report['branches'])==416,'approved coverage')
    roots=[]
    for old in report['roots']:
        ident=old['id']
        if ident not in MENUS:continue
        pkg=a.approved/'positions'/ident/'package';src=pkg/'roots/root-0'
        cp=a.approved/'contracts'/f'{ident}.json';c=load(cp);m=load(src/'manifest.json')
        need(sha(cp)==old['contract_sha256'] and digest(encoded(S.package_inventory(pkg)))==old['package_sha256']==c['package_sha256'],'sealed package')
        need(old['parity']['status']=='PASS' and old['parity']['bootstrap_actions']==0,'approved parity')
        need(sha(src/'root-strategy.json')==old['state_sha256'],'tactic memory')
        need(sha(src/'root-request.json')==m['root_request_sha256']==old['request_sha256'],'root request')
        note=load(src/'root-options.json');need(note['chosen']==old['baseline'] and note['action']['type']==3,'root action')
        q=load(src/'root-request.json');choices=same_target_ids(q,old['baseline'])
        need([v[0] for v in choices]==MENUS[ident],'same-target legal inventory '+ident)
        need(len({tuple(v[1]) for v in choices})==len(choices),'distinct attack footprints')
        roots.append(dict(id=ident,variant=old['variant'],category=old['category'],actor=old['actor'],
            tactic_side=old['tactic_side'],step=old['step'],baseline=old['baseline'],target=note['action']['target'],
            package=str(pkg),contract=str(cp),contract_sha256=sha(cp),package_sha256=c['package_sha256'],
            root_request_sha256=old['request_sha256'],choices=[dict(action=x,hexes=y) for x,y in choices],
            allowed_actions=MENUS[ident]))
    need(len(roots)==8 and sum(len(r['choices']) for r in roots)==36,'root coverage')
    return roots
def job(r,action,seed):
    return dict(root_id=r['id'],variant=r['variant'],category=r['category'],tactic_side=r['tactic_side'],
        step=r['step'],package=r['package'],contract=r['contract'],contract_sha256=r['contract_sha256'],
        root_request_sha256=r['root_request_sha256'],allowed_actions=r['allowed_actions'],action=action,
        seed=seed,policy='greedy005',continuation='strategy',reply_kind='natural')
def launch(a,j):
    lane=a.out/'branches'/f"{j['root_id']}-a{j['action']}-s{j['seed']}-{j['reply_kind']}"
    lane.mkdir(parents=True,exist_ok=False);save(lane/'job.json',j)
    cmd=['bwrap','--die-with-parent','--unshare-pid','--unshare-net','--ro-bind','/','/','--dev','/dev','--proc','/proc','--tmpfs','/tmp','--bind',str(lane),str(lane),'--',sys.executable,'-u',str(HERE/'ranged003_worker.py')]
    for k,v in (('runtime',a.runtime),('weights',a.weights),('out',lane),('job',lane/'job.json')):cmd+=['--'+k,str(v)]
    start=time.monotonic()
    with (lane/'worker.log').open('wb') as log:
        proc=subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,timeout=1400)
    need(proc.returncode==0,'RANGED003 worker failure '+str(lane))
    z=load(lane/'result.json')
    need(z['status']=='PASS' and all(z[k]==j[k] for k in ('root_id','action','seed','reply_kind','contract_sha256','continuation')),'branch identity')
    need(z['snapshot_sha256']==j['root_request_sha256'] and z['bootstrap_actions']==0 and z['prefix_omitted']==j['step']-1,'restore proof')
    need(sha(lane/'opportunities.json')==z['opportunities_sha256'],'legal observation digest')
    return dict(z,lane=str(lane.relative_to(a.out)),result_sha256=sha(lane/'result.json'),process_wall_seconds=time.monotonic()-start)
def reply_jobs(a,roots,rows):
    root={r['id']:r for r in roots};jobs=[];missing=[]
    for z in sorted(rows,key=lambda x:(x['root_id'],x['action'],x['seed'])):
        ev=load(a.out/z['lane']/'opportunities.json');reply=ev['reply']
        if not reply or not reply['alternatives']:
            missing.append(dict(root_id=z['root_id'],action=z['action'],seed=z['seed'],reason='no observed alternate reply'));continue
        for n,opt in enumerate(reply['alternatives'],1):
            plan={k:reply[k] for k in ('step','actor','request_canonical','natural_action','legal_sha256','prefix_hashes')}
            plan['action']=opt['action']
            j=job(root[z['root_id']],z['action'],z['seed']);j.update(reply_kind=f'reply{n}',response_plan=plan,reply_role=opt['role'])
            jobs.append(j)
    return jobs,missing
def mean(xs):return sum(xs)/len(xs) if xs else None
def summarize(a,roots,rows):
    idx={}
    for z in rows:idx.setdefault((z['root_id'],z['action'],z['seed']),[]).append(z)
    result=[]
    for r in roots:
        for seed in SEEDS:
            group=[x for aid in r['allowed_actions'] for x in idx[r['id'],aid,seed]]
            need(len({z['pre_action_rng'] for z in group})==1,'paired root RNG')
        for choice in r['choices']:
            aid=choice['action'];pairs=[]
            for seed in SEEDS:
                def cell(action):
                    g=idx[r['id'],action,seed];natural=[x for x in g if x['reply_kind']=='natural']
                    need(len(natural)==1 and len({x['reply_kind'] for x in g})==len(g),'reply coverage')
                    n=natural[0];ev=load(a.out/n['lane']/'opportunities.json')
                    want=[] if ev['reply'] is None else ev['reply']['alternatives']
                    need(sorted(x['reply_action'] for x in g if x['reply_kind']!='natural')==sorted(x['action'] for x in want),'reply plan coverage')
                    window=ev['window'];ally=[v for v in window if v['side']==r['tactic_side']]
                    enemy=[v for v in window if v['side']!=r['tactic_side']]
                    reply=ev['reply']
                    # First enemy can occur outside the eight-decision window.
                    attacks=[v for v in reply['legal'] if v['type'] in (3,4)] if reply else []
                    target_ids={v['target'] for v in attacks}
                    other=[v for v in ally if v['actor']!=r['actor']]
                    return dict(enemy=n['enemy_loss'],own=n['own_loss'],win=n['win'],
                        min_enemy=min(x['enemy_loss'] for x in g),max_own=max(x['own_loss'] for x in g),
                        min_win=min(x['win'] for x in g),reply_count=len(g)-1,
                        actor_hp_after=n['local']['actor_hp_after_action'],target_hp_after=n['local']['target_hp_after_action'],
                        first_enemy_actor=reply['actor'] if reply else None,
                        first_enemy_attack_targets=len(target_ids) if reply else None,
                        first_enemy_shooter_targets=sum(k.split(':')[1] in ('1','4') for k in target_ids) if reply else None,
                        first_enemy_best_attack_forecast=max((v['forecast_enemy'] for v in attacks),default=None),
                        first_enemy_step=reply['step'] if reply else None,
                        first_enemy_same_actor_as_baseline=None,
                        ally_activations=len(ally),enemy_activations=len(enemy),
                        ally_activations_with_followup=sum(v['root_target_attack_count']>0 for v in ally),
                        ally_actual_followup=sum(v['action']['type'] in (3,4) and v['action']['target']==r['target'] for v in ally),
                        other_ally_activations=len(other),
                        other_ally_activations_with_followup=sum(v['root_target_attack_count']>0 for v in other),
                        other_ally_actual_followup=sum(v['action']['type'] in (3,4) and v['action']['target']==r['target'] for v in other),
                        shooter_remaining=n['tactic_metrics']['own_shooter_remaining'])
                x,b=cell(aid),cell(r['baseline'])
                x['first_enemy_same_actor_as_baseline']=(x['first_enemy_actor']==b['first_enemy_actor']) if x['first_enemy_actor'] and b['first_enemy_actor'] else None
                b['first_enemy_same_actor_as_baseline']=True if b['first_enemy_actor'] else None
                pairs.append(dict(seed=seed,choice=x,baseline=b,enemy_gain=100*(x['enemy']-b['enemy']),
                    own_change=100*(x['own']-b['own']),sampled_min_enemy_gain=100*(x['min_enemy']-b['min_enemy']),
                    sampled_max_own_change=100*(x['max_own']-b['max_own'])))
            keys=('enemy_gain','own_change','sampled_min_enemy_gain','sampled_max_own_change')
            result.append(dict(root_id=r['id'],action=aid,hexes=choice['hexes'],baseline=r['baseline'],pairs=pairs,
                mean={k:mean([p[k] for p in pairs]) for k in keys}))
    return result
def main():
    p=argparse.ArgumentParser()
    for k in ('runtime','weights','approved','out'):p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--workers',type=int,default=12);a=p.parse_args()
    need(1<=a.workers<=min(12,len(os.sched_getaffinity(0))),'worker limit')
    a.out.mkdir(parents=True,exist_ok=False);(a.out/'branches').mkdir()
    report=dict(status='FAILED_OR_PARTIAL',stage='preflight',training=False,promotion=False,
        scope='eight previously seen native equal-army B13 melee states, all36 same-target footprints; new seeds, finite first-enemy-reply stress, not minimax',
        seeds=SEEDS,workers=a.workers,engine=W.ENGINE,model_sha256=W.B,branches=[],errors=[])
    start=time.monotonic()
    def checkpoint(stage):report['stage']=stage;save(a.out/'report.json',report)
    checkpoint('preflight')
    try:
        S.resources(a);W.inputs(a);W.adapted_cold()
        roots=prepare(a);save(a.out/'roots.json',roots);report['roots']=roots
        jobs=[job(r,x['action'],s) for r in roots for s in SEEDS for x in r['choices']]
        need(len(jobs)==144,'natural coverage');save(a.out/'plan.json',jobs)
        def pool(items,n,label):
            S.resources(a);begin=time.monotonic();done=0
            with cf.ThreadPoolExecutor(max_workers=n) as ex:
                it=iter(items);pending={}
                def submit():
                    try:j=next(it)
                    except StopIteration:return
                    pending[ex.submit(launch,a,j)]=j
                for _ in range(n):submit()
                while pending:
                    ready,_=cf.wait(pending,return_when=cf.FIRST_COMPLETED)
                    for f in ready:
                        j=pending.pop(f)
                        try:report['branches'].append(f.result());done+=1
                        except Exception as e:report['errors'].append(dict(job=j,error=repr(e)))
                    checkpoint(label)
                    print('RANGED003_PROGRESS',label,done,'/',len(items),'errors',len(report['errors']),
                          'ETA_s',round((time.monotonic()-begin)/max(1,done)*(len(items)-done),1),flush=True)
                    if not report['errors']:
                        for _ in ready:submit()
            need(done==len(items) and not report['errors'],'phase failed '+label)
            report[label+'_seconds']=time.monotonic()-begin;checkpoint(label)
        # First complete one natural+alternate reply smoke group.
        pool(jobs[:1],1,'natural_smoke')
        first=report['branches'][:]
        # Pin the successful natural branch from the failed 2026-12-26 run.
        # The correction must not alter ordinary continuation or reseed state.
        b=first[0]
        need((b['root_id'],b['action'],b['seed'],b['executed'],b['prefix_omitted'])==('R02',1068,992101,65,14),
             'RANGED003 natural regression identity')
        need(b['decision_sha256']=='3cdaaba4726b967859f0ca559bc96785da90493f4f38db62355e0912059eb637' and
             b['native_sha256']=='6f711e3fa2308c6cba11972f7ee5fad375d64a7e003a2753ec55e8b4b6e16ed3' and
             b['pre_action_rng']=='fd69876d2c0ba06e134665ced1ddf2be71f161a5bbbe17a1e95e3d30618a7f02','natural regression digest')
        probe,missing=reply_jobs(a,roots,first)
        need(len(probe)==2 and [j['response_plan']['action'] for j in probe]==[1097,1113] and
             all(j['response_plan']['step']==16 and j['response_plan']['legal_sha256']=='7c040a533ba0a6143d72cfbb70ee0df01087632cdf5870328db469eb26cd2415' for j in probe),
             'failed enemy reply regression schedule')
        if probe:pool(probe,min(a.workers,len(probe)),'reply_smoke')
        pool(jobs[1:],a.workers,'natural')
        natural=[z for z in report['branches'] if z['reply_kind']=='natural']
        extra,missing=reply_jobs(a,roots,natural)
        need(len(extra)<=288,'reply budget')
        save(a.out/'reply-plan.json',extra);report['missing_replies']=missing;report['planned']=144+len(extra)
        used={(j['root_id'],j['action'],j['seed'],j['reply_kind']) for j in probe}
        rest=[j for j in extra if (j['root_id'],j['action'],j['seed'],j['reply_kind']) not in used]
        pool(rest,a.workers,'replies')
        need(len(report['branches'])==report['planned'],'total branch coverage')
        save(a.out/'paired-summary.json',summarize(a,roots,report['branches']))
        for r in roots:need(digest(encoded(S.package_inventory(Path(r['package']))))==r['package_sha256'],'package changed')
        report.update(status='RANGED003_PASS',natural=len(natural),replies=len(extra),
            executed=sum(z['executed'] for z in report['branches']),prefix_omitted=sum(z['prefix_omitted'] for z in report['branches']))
        return 0
    except BaseException as e:report['error']=repr(e);raise
    finally:
        report['wall_seconds']=time.monotonic()-start;checkpoint('complete' if report['status']=='RANGED003_PASS' else 'partial')
        print('RANGED003_SUMMARY',report['status'],len(report['branches']),flush=True)
if __name__=='__main__':sys.exit(main())
