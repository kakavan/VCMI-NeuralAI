#!/usr/bin/env python3
"""TACTIC002: fresh Castle trajectories, paired action outcomes, warm-start whole-battle models."""
import argparse, collections, gzip, hashlib, json, os, random, shutil, subprocess, sys, time
from pathlib import Path
for k in ('OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS'):
    os.environ[k]='1'
import numpy as np
from r1c_seed_receipt import verify as seed_verify
import tactic002_worker

REVIEW='00660aee7fbad862bbdfd49b1129eb51ed8b7d7a'
GATE_SHA='72bf2d069fda133d95150ccf5f9e9d95b9ac899c6d365dbdc6e484b5d2423ab9'
BASE={'A':'4b3414160171844d3d564c645dfc79a5c1c88cdefcc7a7ea86767a6d1e60766a',
      'B':'0c471bc85ff9c0cbac2c7ac62a34c478faf4d49885fe05aef1feb03d8f2db1bd'}
GEN={'A':20,'B':31}
SOURCE_SEEDS=tuple(range(2100501,2100541))
CONT_SEEDS=tuple(range(930101,930105))
EXAM_FIRST=2200501
EXAM_SEEDS=tuple(range(EXAM_FIRST,EXAM_FIRST+16))
POLICIES=('greedy005','greedy025')
TEAMS=('A','B')
TARGET=32 # per team
MIN_ROOTS=24 # per team, entire capped root excluded
WORKER=Path(__file__).with_name('tactic002_worker.py').resolve()

def need(ok,msg):
    if not ok:raise ValueError(msg)

def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def load(p):return json.loads(Path(p).read_text())

def save(p,z):
    p=Path(p);tmp=p.with_name(p.name+'.tmp')
    tmp.write_text(json.dumps(z,indent=1,allow_nan=False)+'\n');os.replace(tmp,p)

def group(seed):return hashlib.sha256(f'TACTIC002-source:{seed}'.encode()).hexdigest()

def choose_menu(row,seed):
    ids=list(row['legal_ids']);base=row['chosen'];kind=row['action_types']
    need(len(ids)>=4 and len(set(ids))==len(ids) and base in ids,'menu eligibility')
    rng=random.Random(seed*1009+row['turn']*17+row['side'])
    # Pre-outcome selection: baseline, random alternative, other action classes
    # chosen by frozen forecast. No terminal outcomes or reseed state read here.
    random_action=rng.choice(sorted(i for i in ids if i!=base))
    selected=[base,random_action]
    score=lambda a:(float(row['forecast'][ids.index(a)][8]),-float(row['forecast'][ids.index(a)][9]),-a)
    while len(selected)<4:
        other=[a for a in ids if a not in selected]
        unused=[a for a in other if kind[str(a)] not in {kind[str(b)] for b in selected}]
        selected.append(max(unused or other,key=score))
    return selected

def self_test():
    r=dict(legal_ids=[10,20,30,40,50],chosen=10,side=0,turn=7,
        action_types={'10':0,'20':1,'30':2,'40':3,'50':4},
        forecast=[[0.]*8+[i/10,0.] for i in range(5)])
    m=choose_menu(r,2100501)
    need(m==choose_menu(r,2100501) and len(set(m))==4 and m[0]==10,'deterministic menu')
    need(not(set(SOURCE_SEEDS)&set(EXAM_SEEDS)) and not(set(CONT_SEEDS)&set(SOURCE_SEEDS+EXAM_SEEDS)),'seed split')
    need(group(1)!=group(2),'battle grouping')
    print('TACTIC002_SELF_TEST_PASS',flush=True)

def setup(a):
    need(subprocess.check_output(['git','-C',str(a.review),'rev-parse','HEAD'],text=True).strip()==REVIEW,'review pin')
    need(not subprocess.check_output(['git','-C',str(a.review),'status','--porcelain','--untracked-files=no'],text=True).strip(),'review changed')
    sys.path.insert(0,str(a.review/'research/050-qwen-rules'))
    import common as C
    import verify as V
    import engine as E
    import exam
    return C,V,E,exam

def resource(a):
    need(not (a.out.parent/'STOP').exists(),'STOP requested')
    need(shutil.disk_usage(a.out).free>=100*1024**3,'disk reserve 100 GiB')
    avail=int(next(x.split()[1] for x in Path('/proc/meminfo').read_text().splitlines() if x.startswith('MemAvailable:')))
    need(avail>=24*1024**2,'RAM reserve 24 GiB')

def freeze(a,C):
    W=C.W;state=W.state_dir(a.root)
    models={};old={};meta={}
    for t in TEAMS:
        p=W.find_by_sha(state,BASE[t])
        hits=sorted(state.glob(f'*/G{GEN[t]:04d}/{t}/experience.npz'))
        need(hits and len({sha(h) for h in hits})==1,'missing or ambiguous corpus '+t)
        cp=hits[0]
        record=load(cp.parent/'training.json')
        need(record['corpus_sha256']==sha(cp) and record['model_sha256']==BASE[t],'historical training receipt '+t)
        d=a.out/'reference'/t;d.mkdir(parents=True)
        dst=d/'weights.json';shutil.copy2(p,dst)
        need(sha(dst)==BASE[t],'reference weights')
        models[t]=str(dst)
        with np.load(cp,allow_pickle=False) as z:
            x,y,g=z['x'],z['y'],z['groups']
        need(x.ndim==2 and y.shape==(len(x),10) and len(x)==len(g) and np.isfinite(x).all() and np.isfinite(y).all(),'corpus shape')
        need(x.shape[1]==C.T.load(dst)[C.T.ROLES[0]][0].shape[0],'corpus model width')
        old[t]=(x,y,g)
        meta[t]=dict(model=str(p),model_sha256=BASE[t],corpus=str(cp),corpus_sha256=sha(cp),examples=len(x))
    save(a.out/'inputs.json',meta)
    return models,old,meta

def base_job(seed,models,script):
    left,right=TEAMS if (seed-SOURCE_SEEDS[0])%2==0 else TEAMS[::-1]
    return dict(id=f'source-{seed}',script=str(script),args=['--seed',str(seed),'--left',left,'--right',right,'--model-a',models['A'],'--model-b',models['B']])

def terminal(C,case,seed,hashes,policies):
    from castle_common import validate_records
    bp=case/'battle';m=load(case/'lifecycle.json')
    rows=C.rows_of(bp)
    need(rows and [r['turn'] for r in rows]==list(range(1,len(rows)+1)),'journal coverage')
    need(all(r['side'] in (0,1) and r['policy']==policies[r['side']] and r['model_sha256']==hashes[r['policy']] and r['chosen'] in r['legal_ids'] for r in rows),'journal model and legal choice')
    if m['round_limit']:
        cap=load(bp/'round-limit.json')
        need(cap['seed']==seed and cap['model_sha256']==hashes and cap['round']>=cap['max_rounds'] and cap['decisions']==len(rows),'cap receipt')
        need(sha(bp/'round-limit-graph.json')==cap['graph_sha256'],'cap graph hash')
        return rows,None
    z=load(bp/'result.json')
    ends={s:load(bp/f'terminal-{s}.json') for s in (0,1)}
    for side,e in ends.items():
        with gzip.open(bp/f'terminal-{side}-graph.json.gz','rb') as f:raw=f.read()
        need(hashlib.sha256(raw).hexdigest()==e['graph_sha256'],'terminal graph digest')
    audited=validate_records(rows,ends)
    need(all(z[k]==v for k,v in audited.items()) and z['seed']==seed and z['model_sha256']==hashes and z['policies']==list(policies),'terminal result identity')
    need(z['final_values'][1-z['winner']]==0,'loser value')
    return rows,z

def positions(a,C,models,old,script):
    seen=set(str(v) for t in TEAMS for v in old[t][2])
    count=collections.Counter();chosen=[];sources=[]
    modes=(0,4,2,3) # wait, shoot, move, melee; fallback declared before outcomes
    for seed in SOURCE_SEEDS:
        case=a.out/'battles'/f'source-{seed}'
        policy=TEAMS if (seed-SOURCE_SEEDS[0])%2==0 else TEAMS[::-1]
        rows,z=terminal(C,case,seed,BASE,policy)
        sources.append(dict(seed=seed,policies=policy,status='CAP' if z is None else 'COMPLETE',decisions=len(rows),winner=None if z is None else z['winner']))
        if z is None:continue
        for side,team in enumerate(policy):
            if count[team]>=TARGET:continue
            pool=[r for r in rows if r['side']==side and len(r['legal_ids'])>=4 and r['canonical_sha256'] not in seen and not r['inactivity_guard']]
            if not pool:continue
            mode=modes[(seed-SOURCE_SEEDS[0]+side)%len(modes)]
            eligible=[r for r in pool if mode in r['action_types'].values()] or pool
            # One root per side per battle, never rank by observed terminal value.
            r=random.Random(seed*41+side).choice(eligible)
            graph=C.read_graph(case/'battle',r)
            menu=choose_menu(r,seed)
            matrix=C.T.matrix(graph,r)
            need(matrix.shape==(len(r['legal_ids']),old[team][0].shape[1]) and np.isfinite(matrix).all(),'feature shape')
            chosen.append(dict(id=f'{seed}-t{r["turn"]}',seed=seed,turn=r['turn'],side=side,team=team,
                policies=list(policy),models=models,model_sha256=BASE,battle=str(case/'battle'),
                root=r['canonical_sha256'],baseline=r['chosen'],alternatives=menu[1:],menu=menu,
                action_types={str(i):r['action_types'][str(i)] for i in menu},preferred_type=mode,
                x=[matrix[r['legal_ids'].index(i)].tolist() for i in menu],group=group(seed)))
            seen.add(r['canonical_sha256']);count[team]+=1
    save(a.out/'source-summary.json',sources)
    save(a.out/'positions.json',chosen)
    need(all(count[t]==TARGET for t in TEAMS),'insufficient fresh unique roots: '+str(dict(count)))
    return chosen

def job_for(V,p,action,seed,policy,script):
    j=V.job_of(p,action,f'{p["id"]}-a{action}-r{seed}-{policy}',seed,WORKER)
    j['env'].update(TACTIC002_POLICY=policy,TACTIC002_ORIGINAL=str(script))
    return j

def audit_root(a,C,V,p,script):
    from castle_replay003 import intervals,replay_action
    from castle_policy007 import decision
    ref=C.rows_of(p['battle'])
    need(ref[p['turn']-1]['canonical_sha256']==p['root'],'root pin')
    rows_out=[]
    for action in p['menu']:
        for seed in CONT_SEEDS:
            for policy in POLICIES:
                j=job_for(V,p,action,seed,policy,script)
                case=a.out/'battles'/j['id'];bp=case/'battle'
                need(load(case/'lifecycle.json')['job']==C.digest_json(j),'job identity')
                rows,z=terminal(C,case,p['seed'],BASE,p['policies'])
                need(len(rows)>=p['turn'],'root not reached')
                for r in rows[:p['turn']]:
                    need(r['chosen']==replay_action(r,ref,p['turn'],action),'unchanged prefix/root')
                receipt=load(bp/'reseed.json');roll=load(bp/'root-roll.json')
                need((receipt['seed'],receipt['turn'],receipt['side'])==(seed,p['turn'],p['side']) and roll['turn']==p['turn'],'reseed receipt')
                seed_verify(seed,receipt['rng'])
                # Independently recompute the declared suffix decision, never use reseed.
                for i,r in enumerate(rows[p['turn']:],p['turn']):
                    aid,explore,guard,guide=decision(r,rows[:i],p['seed'],r['forecast'])
                    if not guard:
                        ids=r['legal_ids'];f=r['forecast'];margin=.005 if policy=='greedy005' else .025
                        best=max(float(v[8]) for v in f)
                        pool=[k for k in range(len(ids)) if best-float(f[k][8])<=margin]
                        aid=ids[min(pool,key=lambda k:(float(f[k][9]),ids[k]))];explore=False;guide=None
                    need((r['chosen'],r['policy_choice'],r['explore'],r['inactivity_guard'],r['tactic_guide'])==(aid,aid,explore,guard,guide),'suffix choice mismatch')
                item=dict(action=action,seed=seed,policy=policy,case=j['id'],decisions=len(rows),status='CAP' if z is None else 'COMPLETE',
                    journal_sha256=sha(bp/'decisions.jsonl'),receipt_sha256=sha(bp/'reseed.json'))
                if z is not None:
                    measured=intervals(rows,z['final_values'],p['turn'])
                    item.update(y=C.T.labels(measured).tolist(),winner=z['winner'],loss=measured['terminal_loss_pct'])
                rows_out.append(item)
    need(len(rows_out)==32,'root trials')
    return dict(id=p['id'],team=p['team'],root=p['root'],group=p['group'],status='COMPLETE' if all(r['status']=='COMPLETE' for r in rows_out) else 'CAPPED_BLOCK',rows=rows_out)

def train(a,C,positions,table,old,meta,report):
    # All actions in a root receive equal paired continuation coverage. One average
    # per state/action; no best-seed selection. Historical corpus stays immutable.
    new={t:[[],[],[]] for t in TEAMS};samples=[]
    index={p['id']:p for p in positions}
    for block in table:
        if block['status']!='COMPLETE':continue
        p=index[block['id']]
        for i,aid in enumerate(p['menu']):
            rr=[r for r in block['rows'] if r['action']==aid]
            need(len(rr)==8 and {(r['seed'],r['policy']) for r in rr}==set((s,k) for s in CONT_SEEDS for k in POLICIES),'paired seed coverage')
            y=np.mean([r['y'] for r in rr],axis=0,dtype=np.float64).astype(np.float32)
            x=np.asarray(p['x'][i],np.float32)
            new[p['team']][0].append(x);new[p['team']][1].append(y);new[p['team']][2].append(p['group'])
            samples.append(dict(id=p['id'],action=aid,team=p['team'],group=p['group'],target=y.tolist()))
    save(a.out/'new-samples.json',samples)
    report['training']={}
    for i,t in enumerate(TEAMS):
        x,y,g=map(np.asarray,new[t]);ox,oy,og=old[t]
        need(len(x)>=4*MIN_ROOTS and len(x)==len(y)==len(g),'minimum complete root blocks '+t)
        # 8x weight on new measured samples, not eight new observations.
        xx=np.concatenate((ox,np.tile(x,(8,1))))
        yy=np.concatenate((oy,np.tile(y,(8,1))))
        gg=np.concatenate((og,np.tile(g,8)))
        init=C.T.load(a.out/'reference'/t/'weights.json')
        model=C.W.train_from(xx,yy,gg,602002+100000*i,init,epochs=6,lr=.0004)
        d=a.out/'candidate'/t;d.mkdir(parents=True)
        C.T.save(d/'weights.json',model)
        np.savez_compressed(d/'new-experience.npz',x=x,y=y,groups=g)
        need(np.array_equal(C.T.forecasts(x,model),C.T.forecasts(x,C.T.load(d/'weights.json'))),'model roundtrip')
        need(sha(d/'weights.json')!=BASE[t],'weights unchanged')
        report['training'][t]=dict(old_examples=len(ox),new_examples=len(x),new_weight=8,
            new_source_battles=len(set(g.tolist())),model_sha256=sha(d/'weights.json'),
            new_experience_sha256=sha(d/'new-experience.npz'),epochs=6,lr=.0004)
        need(sha(meta[t]['corpus'])==meta[t]['corpus_sha256'] and sha(meta[t]['model'])==BASE[t],'old input changed')
        save(a.out/'report.json',report)
        print('TACTIC002_TRAINED',t,report['training'][t],flush=True)

def examination(a,C,exam):
    C.W.out_dir=lambda root:a.out
    C.W.FROZEN_G0006=dict(BASE) # legacy directory label only; actual hashes are strong references
    exam.SEEDS={'holdout':EXAM_FIRST}
    sys.argv=['exam.py','--root',str(a.root),'--run','tactic002','--set','holdout','--seeds','16','--workers',str(a.workers),
              '--candidate','reference=dir:'+str(a.out/'reference'),'--candidate','candidate=dir:'+str(a.out/'candidate')]
    need(exam.main()==0,'exam incomplete')

def main():
    p=argparse.ArgumentParser()
    for k in ('root','review','lab','gate','out'):p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--workers',type=int,default=8)
    p.add_argument('--exam-only',action='store_true')
    a=p.parse_args()
    need(1<=a.workers<=min(8,len(os.sched_getaffinity(0))),'worker limit')
    C,V,E,exam=setup(a)
    if a.exam_only:examination(a,C,exam);return
    a.out.mkdir(parents=True,exist_ok=False)
    report=dict(status='FAILED_OR_INTERRUPTED',stage='preflight',source_seeds=SOURCE_SEEDS,
        continuation_seeds=CONT_SEEDS,exam_seeds=EXAM_SEEDS,policies=POLICIES,workers=a.workers,
        planned_roots=64,planned_branches=2048,planned_exam=384,promotion=False,
        scope='fresh source battles, one fixed Castle mirror formation; no independent formation holdout')
    def checkpoint(stage):report['stage']=stage;save(a.out/'report.json',report)
    checkpoint('preflight')
    eng=None
    started=time.monotonic()
    try:
        self_test()
        resource(a)
        script=a.review/'research/035-castle/castle_dual011.py'
        tactic002_worker.source(script) # compile exact transformed source before battles
        need(sha(a.gate)==GATE_SHA,'approved Gym R2 report')
        # Existing reviewed engine locks both selfplay and Gym; do not interrupt a running campaign.
        eng=E.Engine(a.root,a.out,a.workers,a.lab)
        V.approved(a.gate,eng)
        report['engine']=eng.identity()
        models,old,meta=freeze(a,C)
        # Prevent source/exam seed reuse with known prior manifests and selfplay reports.
        wanted=set(SOURCE_SEEDS+EXAM_SEEDS)
        store=a.root/'data/factions/castle'
        for path in store.glob('counterfactuals/CASTLE-008-*/report.json'):
            old_seeds=load(path).get('accepted_seeds',[])
            need(not wanted.intersection(s for s in old_seeds if type(s) is int),'historical source seed collision')
        for folder in ('progress036','champion040','tactic002'):
            for path in (store/folder).rglob('manifest.json'):
                old_seeds=load(path).get('seeds',[])
                if isinstance(old_seeds,list):need(not wanted.intersection(s for s in old_seeds if type(s) is int),'exam seed collision')
        checkpoint('source_battles')
        jobs=[base_job(s,models,script) for s in SOURCE_SEEDS]
        save(a.out/'source-plan.json',jobs)
        report['source_cost']=eng.run(jobs);checkpoint('select_roots')
        pp=positions(a,C,models,old,script)
        report['positions_sha256']=sha(a.out/'positions.json')
        report['unique_roots']=len({p['root'] for p in pp})
        report['source_battles']=len({p['seed'] for p in pp})
        report['source_caps']=sum(z['status']=='CAP' for z in load(a.out/'source-summary.json'))
        jobs=[job_for(V,p,act,s,k,script) for p in pp for act in p['menu'] for s in CONT_SEEDS for k in POLICIES]
        need(len(jobs)==len({j['id'] for j in jobs})==2048,'branch plan coverage')
        save(a.out/'branch-plan.json',jobs)
        table=[];report['branch_costs']=[];checkpoint('branches')
        # Smoke is a real training block, not a throwaway engineering stage.
        for off in range(0,len(pp),4):
            resource(a)
            block=pp[off:off+4]
            batch=[job_for(V,p,act,s,k,script) for p in block for act in p['menu'] for s in CONT_SEEDS for k in POLICIES]
            report['branch_costs'].append(eng.run(batch))
            table.extend(audit_root(a,C,V,p,script) for p in block)
            save(a.out/'outcomes.json',table)
            report['branch_done']=sum(len(p['rows']) for p in table)
            report['branch_caps']=sum(r['status']=='CAP' for p in table for r in p['rows'])
            checkpoint('branches')
            print('TACTIC002_PROGRESS',report['branch_done'],'/2048','elapsed_s',round(time.monotonic()-started),
                'branch_ETA_s',round(sum(z.get('wall_seconds',0) for z in report['branch_costs'])/report['branch_done']*(2048-report['branch_done'])),flush=True)
        need(len(table)==64,'complete root accounting')
        report['complete_roots']={t:sum(p['team']==t and p['status']=='COMPLETE' for p in table) for t in TEAMS}
        checkpoint('train')
        train(a,C,pp,table,old,meta,report)
        for t in TEAMS:need(sha(a.out/'reference'/t/'weights.json')==BASE[t],'reference changed')
        need(eng.identity()==report['engine'],'engine changed during collection')
        # Release only this campaign's locks before starting the existing exam runner.
        for lock in eng.locks:lock.close()
        eng=None
        checkpoint('exam')
        cmd=[sys.executable,'-u',str(Path(__file__).resolve()),'--exam-only','--workers',str(a.workers)]
        for k in ('root','review','lab','gate','out'):cmd+=['--'+k,str(getattr(a,k))]
        subprocess.run(cmd,check=True)
        exam_path=a.out/'holdout-tactic002/report.json';z=load(exam_path)
        need(z['seeds']==list(EXAM_SEEDS) and z['reference']=='reference' and len(z['battles'])==384,'exam coverage')
        for t in TEAMS:
            need(z['weights_sha256']['reference/'+t]==BASE[t] and z['weights_sha256']['candidate/'+t]==report['training'][t]['model_sha256'],'exam model identity')
        report.update(status='TACTIC002_COMPLETE',stage='complete',exam_sha256=sha(exam_path),
                      exam_caps=sum(r['status']!='COMPLETE' for r in z['battles']),primary=z['primary_comparisons'])
    except BaseException as e:report['error']=repr(e);raise
    finally:
        if eng is not None:
            for lock in eng.locks:lock.close()
        report['wall_seconds']=time.monotonic()-started
        save(a.out/'report.json',report)
        print('TACTIC002_SUMMARY',a.out/'report.json',report['status'],flush=True)
if __name__=='__main__':main()
