#!/usr/bin/env python3
"""Read-only diagnostic of TACTIC003 source and exam journals; no engine, training or external dependencies."""
import argparse, collections, gzip, hashlib, json, math, sys, tarfile, time
from pathlib import Path

ROOT=Path('/mnt/pci1_hp/Projects/VCMI-NeuralAI')
DEFAULT=ROOT/'data/factions/castle/tactic003/20261226-003039-499974'
PINS={'report.json':'a294f29482408b310d4af0f489e5c68d9817b1b9e4e624068b19cec25b9d14cf',
      'positions.json':'c96eb639fadb9c20a925754f6f8873e4e2ead3b5af2f4ac45a96d7111ba13b96',
      'outcomes.json':'3baaf7ced2ba32221d8851cb258ad9b93a3141d4d8d56275706d681b2c9a8bba',
      'holdout-tactic003/report.json':'97462a9a02e1fb28c44319936d7eb08c39680963cf0445a79e2ae48a7b639ce7'}
BASE={'A':'ee051c3daebcdabcc7b540d682144d9f466334999ea1f660eacadd1550c846f1',
      'B':'d566d42c45f0e55c05ce89814dfb33941abb4bbc1ca1f091c639200728ad6d1e'}
NAMES={0:'WAIT',1:'DEFEND',2:'MOVE',3:'MELEE',4:'SHOOT'}
def need(ok,msg):
    if not ok:raise ValueError(msg)
def sha(path):
    with path.open('rb') as f:
        h=hashlib.sha256()
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
        return h.hexdigest()
def load(path):return json.loads(path.read_text())
def save(path,obj):
    tmp=path.with_suffix(path.suffix+'.tmp')
    tmp.write_text(json.dumps(obj,indent=1,ensure_ascii=False,allow_nan=False)+'\n')
    tmp.replace(path)
def journal(path):
    rows=[json.loads(line) for line in path.read_text().splitlines()]
    need(rows and [r['turn'] for r in rows]==list(range(1,len(rows)+1)),'journal turn coverage')
    need(all(r['side'] in (0,1) and r['chosen'] in r['legal_ids'] and len(r['legal_ids'])==len(set(r['legal_ids'])) and set(r['action_types'])==set(map(str,r['legal_ids'])) for r in rows),'journal action legality')
    return rows
def greedy(row):
    ids=row['legal_ids'];z=row['forecast']
    need(len(ids)==len(z) and all(len(v)==10 and all(math.isfinite(x) for x in v) for v in z),'forecast shape/finite')
    need(not row['inactivity_guard'],'source forced progress')
    best=max(v[8] for v in z)
    return ids[min((i for i in range(len(ids)) if best-z[i][8]<=.005),key=lambda i:(z[i][9],ids[i]))]
def diagnose(a,b,side):
    fields=('side','local_step','round','values','canonical_sha256','legal_ids','action_types')
    for i,(r,s) in enumerate(zip(a,b)):
        changed=[k for k in fields if r[k]!=s[k]]
        if changed:
            return dict(status='STATE_MISMATCH_BEFORE_CHOICE',shared_actions=i,turn=i+1,fields=changed,
                        reference_graph=r['canonical_sha256'],variant_graph=s['canonical_sha256'])
        if r['chosen']!=s['chosen']:
            return dict(status='FIRST_OWN_CHANGE' if r['side']==side else 'FIRST_OPPONENT_CHANGE',
                shared_actions=i,turn=i+1,round=r['round'],active_side=r['side'],legal_count=len(r['legal_ids']),
                canonical_sha256=r['canonical_sha256'],reference_action=r['chosen'],variant_action=s['chosen'],
                reference_type=NAMES[r['action_types'][str(r['chosen'])]],variant_type=NAMES[s['action_types'][str(s['chosen'])]],
                values=r['values'],slots=r.get('slots'),legal_ids=r['legal_ids'],
                actor_identity='not recorded in exam journal; do not infer from queue',forecasts='not recorded in exam journal')
    return dict(status='IDENTICAL_ACTIONS' if len(a)==len(b) else 'LENGTH_MISMATCH',shared_actions=min(len(a),len(b)),reference_steps=len(a),variant_steps=len(b))
def read_exam(run,report,row):
    ident=f"{row['candidate']}-{row['team']}-{row['opponent']}-{row['seed']}-{row['side']}"
    case=run/'holdout-tactic003/battles'/ident
    rec=load(case/'lifecycle.json');job=rec['job']
    need(job['id']==ident and all(job[k]==row[k] for k in ('candidate','team','opponent','seed','side')),'exam job identity')
    life=rec['lifecycle'];need(life['returncode']==0 and not any(life[k] for k in ('timeout','leftover_group','forced_cleanup','group_present_after_cleanup')),'exam process')
    res=case/'battle/result.json';j=case/'battle/decisions.jsonl'
    need(sha(res)==rec['result_sha256']==row['result_sha256'],'exam result hash')
    need(sha(j)==rec['journal_sha256'],'exam journal hash')
    z=load(res)
    side=row['side'];expected={str(side):report['weights_sha256'][row['candidate']+'/'+row['team']]}
    if row['opponent']=='frozen':expected[str(1-side)]=report['frozen_sha256'][row['team']]
    need(z['model_sha256']==rec['model_sha256']==expected and z['seed']==row['seed'] and z['players']==[job['left'],job['right']],'exam model/result identity')
    need(z['status']==row['status']=='COMPLETE' and z['winner'] in (0,1) and int(z['winner']==side)==row['win'] and z['loss_pct'][side]==row['own_loss'] and z['loss_pct'][1-side]==row['enemy_loss'],'exam outcome')
    rows=journal(j)
    need(rows[0]['canonical_sha256']==row['initial_sha256'] and sum(z['decisions'])==len(rows),'exam initial/count')
    need(all(r['policy']==z['players'][r['side']] for r in rows),'exam policy identity')
    return rows
def source_record(run,p,rows):
    r=rows[p['turn']-1];need(r['side']==p['side'] and r['policy']==p['team'] and r['model_sha256']==BASE[p['team']],'source model')
    need(r['canonical_sha256']==p['root'] and r['chosen']==p['baseline'] and set(p['menu'])<=set(r['legal_ids']),'source root')
    rawpath=run/'battles'/f"source-{p['seed']}"/'battle'/f"graph-{p['turn']:04d}.json.gz"
    with gzip.open(rawpath,'rb') as f:raw=f.read()
    need(hashlib.sha256(raw).hexdigest()==r['graph_sha256'],'source raw graph hash')
    det=greedy(r)
    actions=[]
    for aid in p['menu']:
        i=r['legal_ids'].index(aid);v=r['forecast'][i];f=p['actions'][str(aid)]['features']
        need(r['action_types'][str(aid)]==p['action_types'][str(aid)]==p['actions'][str(aid)]['type'],'source menu type')
        need(round(v[8],4)==f['pred_enemy_loss'] and round(v[9],4)==f['pred_own_loss'],'source forecast agreement')
        actions.append(dict(action=aid,type=r['action_types'][str(aid)],forecast=v))
    return dict(id=p['id'],team=p['team'],split=p['split'],seed=p['seed'],group=p['group'],root=p['root'],turn=p['turn'],
        actor=p['actor_alias'],round=r['round'],recorded=p['baseline'],deterministic=det,
        recorded_matches=(det==p['baseline']),deterministic_in_menu=det in p['menu'],explore=r['explore'],
        guard=r['inactivity_guard'],legal_count=len(r['legal_ids']),deterministic_forecast=r['forecast'][r['legal_ids'].index(det)],
        measured_actions=actions,raw_graph_sha256=r['graph_sha256'])
def selftest():
    r=dict(side=0,local_step=1,turn=1,round=1,values=[500,500],canonical_sha256='a',legal_ids=[1,2],action_types={'1':0,'2':3},chosen=1,forecast=[[0.]*8+[.9,.2],[0.]*8+[.904,.3]],inactivity_guard=False)
    need(greedy(r)==1,'near-tie lower own')
    need(greedy(dict(r,forecast=[[0.]*8+[.9,.2],[0.]*8+[.906,.3]]))==2,'larger enemy')
    need(diagnose([r],[dict(r,chosen=2)],0)['status']=='FIRST_OWN_CHANGE','same-state change')
    need(diagnose([r],[dict(r,chosen=2)],1)['status']=='FIRST_OPPONENT_CHANGE','opponent change')
    need(diagnose([r],[dict(r,canonical_sha256='b')],0)['status']=='STATE_MISMATCH_BEFORE_CHOICE','state mismatch')
    need(diagnose([r],[r],0)['status']=='IDENTICAL_ACTIONS','identity')
    print('TACTIC003_DIAG_SELFTEST_PASS',flush=True)
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--run',type=Path,default=DEFAULT)
    parser.add_argument('--selftest',action='store_true')
    a=parser.parse_args();selftest()
    if a.selftest:return 0
    run=a.run.resolve();stamp=time.strftime('%Y%m%d-%H%M%S')+'-'+str(__import__('os').getpid())
    out=ROOT/'diagnostics'/('tactic003-readonly-'+stamp);out.mkdir(parents=True,exist_ok=False)
    archive=ROOT/'archives'/('tactic003-readonly-'+stamp+'.tar.gz')
    archive.parent.mkdir(parents=True,exist_ok=True)
    rep=dict(status='FAILED_OR_PARTIAL',source=str(run),source_pins=PINS,errors=[],new_battles=0,training=False,promotion=False)
    source=[];pairs=[]
    try:
        for name,digest in PINS.items():need(sha(run/name)==digest,'input pin '+name)
        pp=load(run/'positions.json');train=[p for p in pp if p['split']=='train']
        need(len(train)==144 and collections.Counter(p['team'] for p in train)=={'A':72,'B':72},'train split')
        cache={}
        for p in train:
            try:
                seed=p['seed']
                if seed not in cache:cache[seed]=journal(run/'battles'/f'source-{seed}'/'battle/decisions.jsonl')
                source.append(source_record(run,p,cache[seed]))
            except Exception as e:rep['errors'].append(dict(stage='source',id=p['id'],error=repr(e)))
        save(out/'train-baseline-forecasts.json',source)
        rep['source']={t:dict(available=sum(r['team']==t for r in source),
                              exact_recorded=sum(r['team']==t and r['recorded_matches'] for r in source),
                              deterministic_measured=sum(r['team']==t and r['deterministic_in_menu'] for r in source),
                              deterministic_not_measured=sum(r['team']==t and not r['deterministic_in_menu'] for r in source),
                              exploratory=sum(r['team']==t and r['explore'] for r in source)) for t in ('A','B')}
        print('SOURCE_BASELINE',json.dumps(rep['source']),flush=True)
        ex=load(run/'holdout-tactic003/report.json');rows=ex['battles']
        need(len(rows)==576,'exam report count')
        index={(r['candidate'],r['team'],r['opponent'],r['seed'],r['side']):r for r in rows}
        need(len(index)==576,'exam duplicate')
        for team in ('B','A'):
            for opponent in ('attack_first','retaliation_aware','frozen'):
                for seed in ex['seeds']:
                    for side in (0,1):
                        key=(team,opponent,seed,side);base=index[('reference',)+key]
                        try:base_rows=read_exam(run,ex,base)
                        except Exception as e:
                            rep['errors'].append(dict(stage='reference',key=key,error=repr(e)));continue
                        for name in ('candidate','ablation'):
                            try:
                                v=index[(name,)+key];vr=read_exam(run,ex,v)
                                d=diagnose(base_rows,vr,side)
                                pairs.append(dict(team=team,opponent=opponent,seed=seed,side=side,variant=name,
                                    enemy_delta=v['enemy_loss']-base['enemy_loss'],own_delta=v['own_loss']-base['own_loss'],
                                    win_delta=v['win']-base['win'],**d))
                            except Exception as e:rep['errors'].append(dict(stage=name,key=key,error=repr(e)))
                print('EXAM_DIAG_PROGRESS',team,opponent,len(pairs),'/384',flush=True)
        save(out/'exam-first-divergence.json',pairs)
        rep['exam']={}
        for team in ('A','B'):
            for variant in ('candidate','ablation'):
                subset=[p for p in pairs if p['team']==team and p['variant']==variant]
                own=[p for p in subset if p['status']=='FIRST_OWN_CHANGE']
                rep['exam'][team+'/'+variant]=dict(pairs=len(subset),statuses=dict(collections.Counter(p['status'] for p in subset)),
                    first_rounds=dict(collections.Counter(str(p['round']) for p in own)),
                    transition_counts=dict(collections.Counter(p['reference_type']+'->'+p['variant_type'] for p in own)),
                    lost_wins=sum(p['win_delta']==-1 for p in subset),gained_wins=sum(p['win_delta']==1 for p in subset),
                    transitions_lost_wins=dict(collections.Counter(p['reference_type']+'->'+p['variant_type'] for p in own if p['win_delta']==-1)))
        rep['status']='COMPLETE' if len(source)==144 and len(pairs)==384 and not rep['errors'] else 'PARTIAL'
    except Exception as e:
        rep['errors'].append(dict(stage='fatal',error=repr(e)))
    finally:
        if not (out/'train-baseline-forecasts.json').exists():save(out/'train-baseline-forecasts.json',source)
        if not (out/'exam-first-divergence.json').exists():save(out/'exam-first-divergence.json',pairs)
        save(out/'report.json',rep)
        checks={p.name:sha(p) for p in sorted(out.glob('*.json'))}
        save(out/'manifest.json',checks)
        with tarfile.open(archive,'x:gz') as f:
            for p in sorted(out.glob('*.json')):f.add(p,arcname=p.name)
        print('TACTIC003_DIAG',rep['status'],len(source),'train roots',len(pairs),'pairs',len(rep['errors']),'errors',flush=True)
        print('SEND THIS FILE:',archive,flush=True)
        print('SHA256',sha(archive),flush=True)
    return 0 if rep['status']=='COMPLETE' else 1
if __name__=='__main__':sys.exit(main())
