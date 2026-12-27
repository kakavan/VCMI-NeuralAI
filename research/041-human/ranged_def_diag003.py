#!/usr/bin/env python3
"""Read-only SF-GUARD002 defense versus RANGED trace audit. No engine execution or policy change."""
import argparse, collections, hashlib, io, json, statistics, tarfile, time
from pathlib import Path
PIN='44088b30ae21be4084544f5d3997922e54908b70d6ab6ef295f964b4554b3672'
MODES=('ranged','sf','safe')
SEEDS=tuple(range(1000301,1000333))
KEYS=('step','side','serial','chosen','actor','round','values','request_sha256','action')
SHOOTERS=('1:1','1:4')

def need(ok,msg):
    if not ok: raise ValueError(msg)
def load(p): return json.loads(p.read_bytes())
def enc(x): return json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def sha(raw): return hashlib.sha256(raw).hexdigest()
def save(p,x):
    t=p.with_suffix(p.suffix+'.tmp');t.write_bytes(enc(x)+b'\n');t.replace(p)
def native_events(raw):
    out=[]
    for l in raw.decode().splitlines():
        if l.startswith('ACTION '):
            h,*s=l.split(' | ');out.append(' | '.join([h,*sorted(s)]))
        elif l.startswith('HIT '):out.append(l)
    return out

def compact(n):
    return {k:n[k] for k in ('step','round','side','actor','chosen','action','request_sha256','reason','natural_reason','natural_action','plan_event','plan_override','plan_before','plan_after','stacks')}
def state(n):
    st={s['id']:s for s in n['stacks']}
    return {k:{f:st[k][f] for f in ('hp','qty','shots','hexes')} if k in st else dict(hp=0,qty=0,shots=0,hexes=[]) for k in SHOOTERS}
def total(s):return sum(v['hp'] for v in s.values())

def read_lane(source,z):
    lane=source/'fresh'/Path(z['lane']).name
    job=load(lane/'job.json');result=load(lane/'result.json');receipt=load(lane/'receipt-night056.json')
    need(all(job[k]==z[k] for k in ('attacker','defender','seed','action','root_id','contract_sha256')) and job['phase']=='fresh','job identity '+str(lane))
    need(all(z[k]==v for k,v in result.items()) and result['status']=='PASS' and result['bootstrap_actions']==0 and result['prefix_omitted']==0,'result identity '+str(lane))
    names=('result.json','cold-decisions.jsonl','tactic-audit.jsonl','opportunities.json')
    need(set(receipt)==set(names),'receipt schema')
    raw={k:(lane/k).read_bytes() for k in names}
    need(all(sha(v)==receipt[k] for k,v in raw.items()) and receipt['result.json']==z['result_sha256'] and receipt['tactic-audit.jsonl']==z['audit_sha256'] and receipt['opportunities.json']==z['opportunities_sha256'],'receipt hashes '+str(lane))
    dec=[json.loads(l) for l in raw['cold-decisions.jsonl'].splitlines()];notes=[json.loads(l) for l in raw['tactic-audit.jsonl'].splitlines()]
    need(len(dec)==len(notes)==z['executed'] and sha(enc(dec))==z['decision_sha256'],'decision hash/count')
    for i,(d,n) in enumerate(zip(dec,notes)):
        need(d['step']==i+1 and all(d[k]==n[k] for k in KEYS),'decision/trace')
        if i:need(n['memory_before']==notes[i-1]['memory'] and n['plan_before']==notes[i-1]['plan_after'],'memory chain')
    native=(lane/'proof/root-0/suffix-actions.txt').read_bytes();ev=native_events(native)
    need(sum(l.startswith('ACTION ') for l in ev)==len(notes) and sha(enc(ev))==z['native_sha256'],'native digest')
    groups=[]
    for l in ev:
        if l.startswith('ACTION '):groups.append([])
        else:need(bool(groups),'HIT before ACTION');groups[-1].append(l)
    events=[]
    for i,(n,hit) in enumerate(zip(notes,groups)):
        before=state(n);after=state(notes[i+1]) if i+1<len(notes) else None
        if after is not None and before!=after:
            if any(before[k]['hp']!=after[k]['hp'] for k in SHOOTERS):
                events.append(dict(step=n['step'],round=n['round'],side=n['side'],actor=n['actor'],action=n['action'],before=before,after=after,hits=hit,hp_lost=total(before)-total(after)))
        elif after is None:
            # Terminal quantities only; do not impute final top HP.
            events.append(dict(step=n['step'],round=n['round'],side=n['side'],actor=n['actor'],action=n['action'],before=before,after=None,hits=hit,terminal_qty={k:z['metrics']['1']['final_counts'][k] for k in SHOOTERS}))
    evidence={**raw,'job.json':(lane/'job.json').read_bytes(),'receipt-night056.json':(lane/'receipt-night056.json').read_bytes(),'suffix-actions.txt':native}
    return dict(notes=notes,dec=dec,events=events,evidence=evidence,z=z)

def opening(d):
    # Observed timelines only. No causal inference or alignment of later
    # steps across diverged trajectories.
    rounds=[];shots=[];prev=None
    for i,n in enumerate(d['notes']):
        st={v['id']:v for v in n['stacks']}
        h={k:st.get(k,{}).get('hp',0) for k in ('0:1','0:4','1:1','1:4','0:6','1:6')}
        if n['round']!=prev:
            rounds.append(dict(round=n['round'],step=n['step'],hp=h));prev=n['round']
        if n['actor'] in h and n['action']['type'] in (3,4):
            after={v['id']:v['hp'] for v in d['notes'][i+1]['stacks']} if i+1<len(d['notes']) else None
            shots.append(dict(step=n['step'],round=n['round'],actor=n['actor'],target=n['action']['target'],
                              kind=n['action']['type'],reason=n['reason'],hp_before=h,
                              hp_after={k:after.get(k,0) for k in h} if after is not None else None))
    return dict(winner=d['z']['metrics']['1']['win'],round_starts=rounds,shooter_angel_attacks=shots)
def compare(base,cand):
    a,b=base['dec'],cand['dec'];n=0
    while n<min(len(a),len(b)) and a[n]==b[n]:n+=1
    kind='identical' if n==len(a)==len(b) else 'length_only' if n==min(len(a),len(b)) else 'same_observation_changed_action' if all(a[n][k]==b[n][k] for k in KEYS if k not in ('chosen','action')) else 'observation_divergence'
    first=None
    if n<min(len(a),len(b)):
        x,y=base['notes'][n],cand['notes'][n]
        first=dict(base=compact(x),candidate=compact(y),shooters_base=state(x),shooters_candidate=state(y),target_changed=x['action']['target']!=y['action']['target'],footprint_changed=x['action']['end_hexes']!=y['action']['end_hexes'])
    def later(d):return [e for e in d['events'] if e['step']>n]
    def overrides(d):return [compact(x) for x in d['notes'] if x['step']>n and x['side']==1 and x['plan_override']]
    return dict(seed=cand['z']['seed'],mode=cand['z']['defender'],prefix=n,kind=kind,first=first,
        shooter_delta_pp=100*(cand['z']['metrics']['1']['own_shooter_remaining']-base['z']['metrics']['1']['own_shooter_remaining']),
        own_delta_pp=100*(cand['z']['metrics']['1']['own_loss']-base['z']['metrics']['1']['own_loss']),
        base_shooter_events=later(base),candidate_shooter_events=later(cand),candidate_overrides=overrides(cand),
        base_opening=opening(base),candidate_opening=opening(cand),base_win=base['z']['metrics']['1']['win'],candidate_win=cand['z']['metrics']['1']['win'],
        base_own_loss_pp=100*base['z']['metrics']['1']['own_loss'],candidate_own_loss_pp=100*cand['z']['metrics']['1']['own_loss'],
        base_enemy_loss_pp=100*base['z']['metrics']['1']['enemy_loss'],candidate_enemy_loss_pp=100*cand['z']['metrics']['1']['enemy_loss'])

def cohort(rr):
    def mean(k):return statistics.mean(r[k] for r in rr) if rr else None
    def first(r):
        if not r['first']:return 'none'
        n=r['first']['candidate']
        return str((n['side'],n['actor'],n['plan_event'],n['action']['type'],n['action']['target']))
    rounds={}
    for r in rr:
        for q in r['candidate_opening']['round_starts']:
            rounds.setdefault(q['round'],[]).append(q['hp'])
    hp_by_round={str(k):dict(observed=len(v),mean_hp={u:statistics.mean(x[u] for x in v) for u in v[0]}) for k,v in sorted(rounds.items())}
    return dict(pairs=len(rr),seeds=[r['seed'] for r in rr],mean_own_loss_pp=mean('candidate_own_loss_pp'),
        mean_enemy_loss_pp=mean('candidate_enemy_loss_pp'),mean_own_delta_pp=mean('own_delta_pp'),
        mean_common_prefix=mean('prefix'),first_kind=dict(collections.Counter(r['kind'] for r in rr)),
        first_changed_action=dict(collections.Counter(first(r) for r in rr)),
        first_changed_round=dict(collections.Counter(str(r['first']['candidate']['round']) if r['first'] else 'none' for r in rr)),
        mean_actual_overrides=statistics.mean(len(r['candidate_overrides']) for r in rr) if rr else None,
        round_start_hp=hp_by_round)

def summarize_pairs(rows):
    summary={}
    for m in MODES[1:]:
        rr=[r for r in rows if r['mode']==m]
        wins=[r for r in rr if r['candidate_win']]
        losses=[r for r in rr if not r['candidate_win']]
        improved=[r for r in rr if r['own_delta_pp'] < -1e-9]
        worse=[r for r in rr if r['own_delta_pp'] > 1e-9]
        same=[r for r in rr if abs(r['own_delta_pp']) <= 1e-9]
        summary[m]=dict(pairs=len(rr),defense_wins=len(wins),base_wins=sum(r['base_win'] for r in rr),
            win_transitions=dict(collections.Counter(f"{int(r['base_win'])}->{int(r['candidate_win'])}" for r in rr)),
            wins=cohort(wins),losses=cohort(losses),
            own_loss_improved=cohort(improved),own_loss_worse=cohort(worse),own_loss_same=cohort(same),
            shooter_delta_pp_mean=statistics.mean(r['shooter_delta_pp'] for r in rr) if rr else None)
    return summary

def main():
    p=argparse.ArgumentParser();p.add_argument('--source',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--sample',type=int);a=p.parse_args()
    need(not a.out.exists(),'archive exists');a.out.parent.mkdir(parents=True,exist_ok=True)
    tmp=a.out.with_suffix(a.out.suffix+'.partial');need(not tmp.exists(),'partial archive exists')
    rows=[];manifest=[];report=dict(status='FAILED_OR_PARTIAL',scope='SF-GUARD002 defense vs RANGED; observational only',source=str(a.source),sample=a.sample,completed_seeds=[],error=None);start=time.monotonic()
    with tarfile.open(tmp,'x:gz',compresslevel=3) as tar:
        def add(name,raw):
            info=tarfile.TarInfo(name);info.size=len(raw);info.mode=0o644;tar.addfile(info,io.BytesIO(raw));manifest.append(dict(path=name,bytes=len(raw),sha256=sha(raw)))
        try:
            raw=(a.source/'fresh-results.json').read_bytes();need(sha(raw)==PIN,'source fresh results pin');results=json.loads(raw);need(len(results)==736,'source fresh size')
            idx={(z['attacker'],z['defender'],z['seed']):z for z in results};need(len(idx)==len(results),'duplicate source result')
            seeds=(a.sample,) if a.sample is not None else SEEDS;need(all(s in SEEDS for s in seeds),'sample seed')
            for k in seeds:
                group={m:read_lane(a.source,idx['ranged',m,k]) for m in MODES}
                need(len({d['z']['pre_action_rng'] for d in group.values()})==1,'paired root RNG')
                for m,d in group.items():
                    for name,v in d['evidence'].items():add(f'traces/{k}/{m}/{name}',v)
                    if m!='ranged':rows.append(compare(group['ranged'],d))
                report['completed_seeds'].append(k);print('RANGED_DEF_DIAG',len(report['completed_seeds']),'/',len(seeds),'seed',k,flush=True)
            report['status']='SAMPLE_PASS' if a.sample is not None else 'RANGED_DEF_DIAG003_COMPLETE'
        except BaseException as e:report['error']=repr(e)
        finally:
            summary=summarize_pairs(rows)
            report.update(summary=summary,wall_seconds=time.monotonic()-start)
            add('comparisons.json',enc(rows));add('report.json',enc(report));info=tarfile.TarInfo('manifest.json');data=enc(dict(files=manifest,source=str(a.source)));info.size=len(data);tar.addfile(info,io.BytesIO(data))
    with tarfile.open(tmp,'r:gz') as tar:
        for r in manifest:
            b=tar.extractfile(r['path']).read();need(len(b)==r['bytes'] and sha(b)==r['sha256'],'archive hash '+r['path'])
    tmp.rename(a.out);print(json.dumps(report,indent=2));print('ARCHIVE',a.out,flush=True)
    return int(report['status'] not in ('SAMPLE_PASS','RANGED_DEF_DIAG003_COMPLETE'))
if __name__=='__main__':raise SystemExit(main())
