#!/usr/bin/env python3
"""OPENING001: six distinct observed B opening states, exact paired interventions, native capture probe."""
import argparse,collections,fcntl,hashlib,json,math,os,shutil,subprocess,sys,time
from pathlib import Path
import numpy as np
import tactic002 as T
import tactic003_readonly as D
import opening001_worker as W
from r1c_seed_receipt import verify as seed_verify
need,sha,load,save=T.need,T.sha,T.load,T.save
HERE=Path(__file__).resolve().parent
OLD=D.DEFAULT
DIAG_SHA='10aa4ce386071c430b52a213b5c6bcae594d2823c3c90ffbb57698992829a362'
DIAG_ARCHIVE=D.ROOT/'archives/tactic003-readonly-20261226-135359-757602.tar.gz'
DIAG_ARCHIVE_SHA='c7379cedba5fe552146e201c1bc45b0c24f8dbcd3db94e02a7881fcfea1298b9'
B=D.BASE['B']
TRANSITIONS={(906,904),(888,883),(874,870)}
SEEDS=tuple(range(950101,950109))
POLICIES=('greedy005','greedy025')
NATIVE=D.ROOT/'programs/checkpoint-search-r1c-systemort-runtime'

def choose_roots(a,exam):
    import tarfile
    need(sha(DIAG_ARCHIVE)==DIAG_ARCHIVE_SHA,'read-only archive pin')
    with tarfile.open(DIAG_ARCHIVE,'r:gz') as f:raw=f.extractfile('exam-first-divergence.json').read()
    need(hashlib.sha256(raw).hexdigest()==DIAG_SHA,'divergence digest')
    diag=json.loads(raw)
    index={(r['candidate'],r['team'],r['opponent'],r['seed'],r['side']):r for r in exam['battles']}
    groups=collections.defaultdict(list)
    for r in diag:
        pair=(r.get('reference_action'),r.get('variant_action'))
        if r['team']=='B' and r['variant']=='candidate' and pair in TRANSITIONS:
            need(r['status']=='FIRST_OWN_CHANGE' and r['round']==1 and r['turn'] in (1,2),'opening scope')
            groups[r['canonical_sha256']].append(r)
    need(len(groups)==6 and sum(map(len,groups.values()))==82,'six unique roots / 82 observed pairs')
    roots=[]
    for i,(h,rs) in enumerate(sorted(groups.items())):
        # Select by provenance, not terminal outcomes: prefer B-vs-B reference then lowest seed.
        r=min(rs,key=lambda r:(r['opponent']!='frozen',r['seed'],r['opponent'],r['side']))
        key=('B',r['opponent'],r['seed'],r['side'])
        base=D.read_exam(a.old,exam,index[('reference',)+key])
        var=D.read_exam(a.old,exam,index[('candidate',)+key])
        measured=D.diagnose(base,var,r['side'])
        need(all(measured[k]==r[k] for k in ('status','turn','canonical_sha256','reference_action','variant_action')),'first divergence identity')
        prefix=[{k:v[k] for k in ('turn','side','round','values','canonical_sha256','legal_ids','action_types','chosen')} for v in base[:r['turn']]]
        roots.append(dict(id=f'O{i+1:02d}',root=h,turn=r['turn'],side=r['side'],source_seed=r['seed'],source_opponent=r['opponent'],
            occurrences=len(rs),baseline=r['reference_action'],variant=r['variant_action'],prefix=prefix))
    return roots

def job(a,p,action,reseed,policy,phase):
    tag=f"{phase}-{p['id']}-a{action}-s{reseed or 0}-{policy}"
    plan=dict(p,action=action,reseed=reseed,policy=policy)
    path=a.out/'plans'/f'{tag}.json';save(path,plan)
    env={'OPENING_PLAN':str(path),'OPENING_SOURCE':str(a.review/'research/036-progress/exam_dual.py')}
    # Native GameRandomizer::begin requires both env values to match the one-shot file.
    if reseed is not None:
        env.update(CASTLE_RESEED=str(reseed),CASTLE_RESEED_TURN=str(p['turn']))
    W.check_reseed_env(plan,env)
    return dict(id=tag,script=str(HERE/'opening001_worker.py'),
        args=['--seed',str(p['source_seed']),'--left','model:'+str(a.weight),'--right','model:'+str(a.weight)],
        env=env)

def audit(a,C,j,p,action,reseed):
    from castle_common import validate_records
    import gzip
    case=a.out/'battles'/j['id'];bp=case/'battle';m=load(case/'lifecycle.json')
    need(m['job']==C.digest_json(j) and not m['round_limit'],'job/cap receipt')
    rows=D.journal(bp/'decisions.jsonl');z=load(bp/'result.json')
    need(z['seed']==p['source_seed'] and z['status']=='COMPLETE' and z['model_sha256']=={'0':B,'1':B},'terminal identity')
    need(z['players']==['model:'+str(a.weight)]*2 and all(r['policy']==z['players'][r['side']] for r in rows),'both players frozen')
    ends={s:load(bp/f'terminal-{s}.json') for s in (0,1)}
    for side,e in ends.items():
        with gzip.open(bp/f'terminal-{side}-graph.json.gz','rb') as f:raw=f.read()
        need(hashlib.sha256(raw).hexdigest()==e['graph_sha256'],'terminal graph digest')
    audited=validate_records(rows,ends)
    need(all(z[k]==v for k,v in audited.items()) and z['final_values'][1-z['winner']]==0,'terminal verification')
    need(len(rows)>=p['turn'],'root coverage')
    for i,e in enumerate(p['prefix']):
        r=rows[i]
        need(all(r[k]==e[k] for k in e if k!='chosen'),'prefix exact canonical state')
        need(r['chosen']==(action if i+1==p['turn'] else e['chosen']),'single forced action')
    root=load(bp/'opening-root.json')
    need(root['canonical_sha256']==p['root'] and root['legal_ids']==p['prefix'][-1]['legal_ids'],'root observation')
    if reseed is not None:
        receipt=load(bp/'reseed.json');roll=load(bp/'root-roll.json')
        need((receipt['seed'],receipt['turn'],receipt['side'])==(reseed,p['turn'],p['side']) and roll['turn']==p['turn'],'root reseed')
        seed_verify(reseed,receipt['rng'])
        need(not (bp/'native-reseed-request.txt').exists() and (bp/'native-reseed-request.txt.consumed').is_file(),'one shot request')
    else:need(not (bp/'reseed.json').exists(),'unseeded capture')
    s=p['side']
    # Preserve measured 1/3/5-decision and terminal losses from root onward.
    def loss(v):return [100*(x-y)/x for x,y in zip(z['initial_values'],v)]
    horizons={}
    for n in (1,3,5):
        i=p['turn']-1+n
        v=rows[i]['values'] if i<len(rows) else z['final_values']
        delta=[100*(x-y)/start for x,y,start in zip(rows[p['turn']-1]['values'],v,z['initial_values'])]
        horizons[str(n)]=dict(own=delta[s],enemy=delta[1-s])
    return dict(id=p['id'],action=action,seed=reseed,policy=load(Path(j['env']['OPENING_PLAN']))['policy'],winner=z['winner'],
        enemy_loss=z['loss_pct'][1-s],own_loss=z['loss_pct'][s],win=int(z['winner']==s),decisions=len(rows),
        horizons=horizons,root_sha256=sha(bp/'opening-root.json'),journal_sha256=sha(bp/'decisions.jsonl'),
        result_sha256=sha(bp/'result.json'),seconds=m['seconds'],case=j['id'])

def menu(p,root):
    ids=root['legal_ids'];z=root['forecast'];features=root['features']
    selected=[p['baseline'],p['variant']]
    def add(kind,rank):
        pool=[i for i in ids if i not in selected and features[str(i)]['type']==kind]
        if pool:selected.append(max(pool,key=rank))
    # Legal WAIT, then one lower-exposure support move. Keep all actual menu IDs.
    add(0,lambda i:-i)
    def score(i):
        f=features[str(i)]['features'];v=z[ids.index(i)]
        return (f['near_ally_value']+f['shooter_cover_gain']-2*(f['melee_threat_value']+f['shoot_threat_value']),v[8],-v[9],-i)
    add(2,score)
    need(2<=len(selected)<=4 and len(set(selected))==len(selected) and set(selected)<=set(ids),'root menu')
    return selected

def summaries(C,roots,rows):
    idx={(r['id'],r['action'],r['seed'],r['policy']):r for r in rows}
    need(len(idx)==len(rows),'unique paired keys')
    result=[]
    for p in roots:
        for aid in p['menu'][1:]:
            comparisons={}
            for name,seeds in (('first4',SEEDS[:4]),('second4',SEEDS[4:]),('all8',SEEDS)):
                d=[]
                for s in seeds:
                    for k in POLICIES:
                        a,b=idx[p['id'],aid,s,k],idx[p['id'],p['baseline'],s,k]
                        d.append(dict(seed=s,policy=k,enemy=a['enemy_loss']-b['enemy_loss'],own=a['own_loss']-b['own_loss'],win=a['win']-b['win']))
                grouped={s:[v['enemy'] for v in d if v['seed']==s] for s in seeds}
                e,ci=C.interval(grouped)
                comparisons[name]=dict(enemy_gain=e,enemy_ci95=ci,own_change=float(np.mean([v['own'] for v in d])),win_change=float(np.mean([v['win'] for v in d])),
                    by_policy={k:dict(enemy_gain=float(np.mean([v['enemy'] for v in d if v['policy']==k])),own_change=float(np.mean([v['own'] for v in d if v['policy']==k]))) for k in POLICIES},pairs=d)
            result.append(dict(id=p['id'],baseline=p['baseline'],action=aid,comparison=comparisons))
    return result

def native(a,roots):
    from opening001_native import ENGINE
    result=[]
    if not all((NATIVE/'bin'/k).is_file() and sha(NATIVE/'bin'/k)==v for k,v in ENGINE.items()):
        return [{'status':'BLOCKED','reason':'pinned native R1C runtime unavailable'}]
    need(shutil.disk_usage(a.out).free>=100*1024**3,'native disk reserve')
    with (a.root/'castle-dual042/campaign.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        for step in (1,2):
            lane=a.out/f'native-step{step}';lane.mkdir()
            cmd=['bwrap','--die-with-parent','--unshare-pid','--unshare-net','--ro-bind','/','/','--dev','/dev','--proc','/proc','--tmpfs','/tmp','--bind',str(lane),str(lane),'--',sys.executable,'-u',str(HERE/'opening001_native.py'),
                '--runtime',str(NATIVE),'--weights',str(a.weight),'--out',str(lane),'--roots',str(a.out/'roots.json'),'--step',str(step)]
            begin=time.monotonic()
            try:
                with (lane/'worker.log').open('wb') as f:p=subprocess.run(cmd,stdout=f,stderr=subprocess.STDOUT,timeout=300)
                z=load(lane/'native-result.json')
                need(p.returncode==0 and z['status']=='NATIVE_CAPTURE_PASS','native capture failed')
                result.append(dict(z,wall_seconds=time.monotonic()-begin))
            except Exception as e:
                result.append(dict(step=step,status='FAILED',error=repr(e)))
    return result

def main():
    p=argparse.ArgumentParser()
    for k in ('root','review','lab','gate','out'):p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--old',type=Path,default=OLD);p.add_argument('--workers',type=int,default=8)
    a=p.parse_args();need(1<=a.workers<=min(8,len(os.sched_getaffinity(0))),'worker limit')
    C,V,E,exam_module=T.setup(a)
    a.out.mkdir(parents=True,exist_ok=False);(a.out/'plans').mkdir()
    rep=dict(status='FAILED_OR_PARTIAL',stage='preflight',promotion=False,training=False,training_labels=0,
        continuation_seeds=SEEDS,policies=POLICIES,scope='six previously diagnosed opening graphs; exploratory interventions, not independent full-battle evaluation',
        native_scope='new snapshot capture/shadow parity only; arbitrary cold restore whitelist remains unresolved')
    started=time.monotonic();eng=None
    def checkpoint(stage):rep['stage']=stage;save(a.out/'report.json',rep)
    checkpoint('preflight')
    try:
        T.resource(a);W.transform(a.review/'research/036-progress/exam_dual.py')
        need(sha(a.gate)==T.GATE_SHA,'Gym R2 gate')
        need(sha(a.old/'holdout-tactic003/report.json')==D.PINS['holdout-tactic003/report.json'],'original exam pin')
        a.weight=a.out/'weights-B.json';shutil.copy2(a.old/'reference/B/weights.json',a.weight)
        need(sha(a.weight)==B,'frozen B weight')
        roots=choose_roots(a,load(a.old/'holdout-tactic003/report.json'));save(a.out/'roots.json',roots)
        eng=E.Engine(a.root,a.out,a.workers,a.lab);V.approved(a.gate,eng);rep['engine']=eng.identity()
        checkpoint('exact_root_capture')
        controls=[job(a,r,r['baseline'],None,'greedy005','capture') for r in roots]
        rep['capture_cost']=eng.run(controls)
        captures=[]
        for r,j in zip(roots,controls):
            item=audit(a,C,j,r,r['baseline'],None)
            bp=a.out/'battles'/j['id']/'battle';root=load(bp/'opening-root.json')
            r['menu']=menu(r,root);r['actor']=root['actor'];r['menu_actions']={str(i):root['actions'][str(i)] for i in r['menu']}
            # For selected B-v-B historical prefixes, unseeded full exact trajectory must reproduce.
            if r['source_opponent']=='frozen':
                oldbp=a.old/'holdout-tactic003/battles'/f"reference-B-frozen-{r['source_seed']}-{r['side']}"/'battle'
                oldrows=D.journal(oldbp/'decisions.jsonl');newrows=D.journal(bp/'decisions.jsonl')
                d=D.diagnose(oldrows,newrows,r['side'])
                oldz=load(oldbp/'result.json');newz=load(bp/'result.json')
                need(d['status']=='IDENTICAL_ACTIONS' and all(newz[k]==oldz[k] for k in ('winner','final_values','loss_pct')),'unseeded B/B full replay differs')
                item['historical_full_parity']=True
            else:item['historical_full_parity']=None # different opponent only after the forced prefix
            captures.append(item)
        save(a.out/'roots.json',roots);save(a.out/'captures.json',captures)
        # Snapshot capture is independent of Gym. Release Gym locks before native,
        # then re-acquire and recheck identity before mass branches.
        for lock in eng.locks:lock.close()
        eng=None;checkpoint('native_capture')
        try:rep['native']=native(a,roots)
        except Exception as e:rep['native']=[dict(status='FAILED',error=repr(e))]
        checkpoint('branches')
        eng=E.Engine(a.root,a.out,a.workers,a.lab);V.approved(a.gate,eng)
        need(eng.identity()==rep['engine'],'Gym identity after native')
        work=[(r,aid,s,k,job(a,r,aid,s,k,'branch')) for r in roots for aid in r['menu'] for s in SEEDS for k in POLICIES]
        rep['planned_branches']=len(work);need(192<=len(work)<=384,'bounded branches')
        save(a.out/'branch-plan.json',[j for _,_,_,_,j in work])
        table=[];rep['costs']=[]
        # Eight jobs from the actual plan, spanning turn 1 and turn 2,
        # baseline/variant and both policies. They count toward the final plan.
        early=next(r for r in roots if r['turn']==1)
        later=next(r for r in roots if r['turn']==2)
        smoke=[v for v in work if v[0]['id'] in (early['id'],later['id'])
               and v[1] in (v[0]['baseline'],v[0]['variant']) and v[2]==SEEDS[0]]
        need(len(smoke)==8,'seeded smoke coverage')
        smoke_ids={v[4]['id'] for v in smoke}
        remaining=[v for v in work if v[4]['id'] not in smoke_ids]
        blocks=[smoke]+[remaining[i:i+64] for i in range(0,len(remaining),64)]
        rep['smoke_jobs']=sorted(smoke_ids)
        checkpoint('seeded_smoke')
        for block_index,block in enumerate(blocks):
            T.resource(a)
            rep['costs'].append(eng.run([j for _,_,_,_,j in block]))
            for r,aid,s,k,j in block:
                row=audit(a,C,j,r,aid,s);original=next(x for x in captures if x['id']==r['id'])
                need(row['root_sha256']==original['root_sha256'],'root full capture differs across branches')
                table.append(row)
            save(a.out/'outcomes.json',table);rep['completed_branches']=len(table)
            if block_index==0:
                rep['seeded_smoke']='PASS'
                print('OPENING001_SEEDED_SMOKE_PASS',len(table),flush=True)
            checkpoint('branches')
            elapsed=time.monotonic()-started
            print('OPENING001_PROGRESS',len(table),'/',len(work),'elapsed_min',round(elapsed/60,1),'ETA_min',round(sum(x['wall_seconds'] for x in rep['costs'])/len(table)*(len(work)-len(table))/60,1),flush=True)
        need(len(table)==len(work),'branch coverage')
        need(eng.identity()==rep['engine'] and sha(a.weight)==B,'frozen inputs')
        save(a.out/'paired-summary.json',summaries(C,roots,table))
        rep.update(status='OPENING001_COMPLETE',stage='complete',native_capture_count=sum(x['status']=='NATIVE_CAPTURE_PASS' for x in rep['native']))
    except BaseException as e:rep['error']=repr(e);raise
    finally:
        if eng:
            for lock in eng.locks:lock.close()
        rep['wall_seconds']=time.monotonic()-started
        save(a.out/'report.json',rep);print('OPENING001_SUMMARY',rep['status'],a.out/'report.json',flush=True)
if __name__=='__main__':main()
