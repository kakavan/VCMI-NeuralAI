#!/usr/bin/env python3
"""Read-only native research R1 export; no engine, training or future-state inputs."""
import argparse,collections,inspect,json,sys,time,tarfile,hashlib,io
from pathlib import Path
import numpy as np
from import_human041 import atomic,encoded,digest,need
from prepare_roots_r1b import load,sha
from snapshot001 import package_inventory
from opening001_native import B
from tactic001 import outcome
REPORT='6f5418245f11d640adf1f77091b222c85d5bf3abb38342b5e51add4f9d611326'
SEEDS=tuple(range(980101,980105))
POLICIES=('greedy005','greedy025')
ROOT=Path('/mnt/pci1_hp/Projects/VCMI-NeuralAI')
DEFAULT=ROOT/'castle-native-research-r1/20261226-160125-817530'
def save(p,z):atomic(p,encoded(z))
def export(a,out,rep):
    need(sha(a.source/'report.json')==REPORT,'approved native report')
    r=load(a.source/'report.json');need(r['status']=='NATIVE_RESEARCH_R1_PASS' and len(r['roots'])==12 and len(r['branches'])==384,'approved coverage')
    need(sha(a.weights)==B==r['model_sha256'],'frozen weights')
    sys.path.insert(0,str(a.runtime/'native-docs/research/039-native'))
    import play_native039 as P
    model=P.load(a.weights)
    # Record actual runtime feature implementation, not inferred schema equivalence.
    funcs={k:getattr(P,k) for k in ('matrix','forecasts','greedy','tactics','normalize','scene','previous')}
    rep['feature_sources']={k:dict(module=v.__module__,sha256=sha(Path(inspect.getsourcefile(v)))) for k,v in funcs.items()}
    rep['native_wrapper_sha256']=sha(Path(P.__file__))
    rep['model_sha256']=B
    idx={(z['root_id'],z['action'],z['seed'],z['policy']):z for z in r['branches']}
    need(len(idx)==384,'unique branches')
    root_rows=[];samples=[];pairs=[]
    for p in r['roots']:
        ident=p['id'];pkg=a.source/'sources'/ident/'package';src=pkg/'roots/root-0'
        need(digest(encoded(package_inventory(pkg)))==p['package_sha256'],'package pin')
        m=load(src/'manifest.json');q=load(src/'root-request.json')
        need(sha(src/'root-request.json')==p['root_request_sha256']==m['root_request_sha256'],'root pin')
        text=(src/'root-render.txt').read_text();graph=json.loads(P.normalize(json.dumps(q['graph'],allow_nan=False).encode()))
        row=dict(side=q['side'],round=q['round'],values=q['values'],legal_ids=graph['active_action_ids'],action_types=q['action_types'],
                 slots={k:P.cells(text,k) for k in P.ROWS})
        ids=row['legal_ids'];need(ids==m['legal_ids'] and row['action_types']==m['action_types'],'legal menu identity')
        need(row['side']==p['side'] and digest(P.normalize(json.dumps(q['graph'],allow_nan=False).encode()))==p['canonical_sha256'],'root state identity')
        hist=P.previous((src/'prefix-actions.txt').read_text(),q['creature_values'],q['start_total'])
        need(len(hist)==p['step']-1,'prefix length')
        x=np.asarray(P.matrix(graph,row));z=np.asarray(P.forecasts(x,model));t=P.tactics(graph,row)
        need(x.shape==(len(ids),901) and z.shape==(len(ids),10) and np.isfinite(x).all() and np.isfinite(z).all(),'feature/forecast shape')
        base=int(P.greedy(row,hist,z,t));need(base==m['chosen']==p['baseline'],'exact full-menu baseline')
        facts=P.scene(graph,row,P.board_rows(text),P.NAMES,set(ids))
        need(facts['actor']==p['actor'],'actor identity')
        # Prediction data are separate from observed outcomes. Never include seed, terminal or RNG state in x.
        root_rows.append(dict(id=ident,group=p['source_group'],side=p['side'],step=p['step'],round=row['round'],actor=p['actor'],
            canonical_sha256=p['canonical_sha256'],baseline=base,legal_ids=ids,menu=p['menu'],
            actions={str(i):facts['actions'][str(i)] for i in p['menu']},full_menu_forecasts=z.tolist()))
        for aid in p['menu']:
            i=ids.index(aid);observed=[]
            for s in SEEDS:
                for k in POLICIES:
                    b=idx[ident,aid,s,k];lane=a.source/'branches'/f'{ident}-a{aid}-s{s}-{k}'
                    need(sha(lane/'result.json')==b['result_sha256'],'branch result pin')
                    raw=load(lane/'result.json');need(all(b[k]==v for k,v in raw.items()),'result identity')
                    need(b['status']=='PASS' and b['bootstrap_actions']==0 and b['snapshot_sha256']==p['root_request_sha256'],'restore proof')
                    need(b['action_semantics']==facts['actions'][str(aid)],'root action semantics')
                    measured=outcome(b['terminal'],q);need(all(measured[k]==b[k] for k in measured),'terminal outcome')
                    observed.append(dict(seed=s,policy=k,enemy=b['enemy_loss'],own=b['own_loss'],win=b['win']))
            samples.append(dict(id=ident,group=p['source_group'],action=aid,baseline=base,is_baseline=aid==base,
                features=x[i].tolist(),expert_forecasts=z[i,:8].tolist(),base_forecast=z[i,8:].tolist(),
                measured=observed,mean_target=[float(np.mean([v[k] for v in observed])) for k in ('enemy','own')]))
        group=[v for v in samples if v['id']==ident];anchor=next(v for v in group if v['is_baseline'])
        for v in group:
            if v['is_baseline']:continue
            ds=[]
            for a1,b1 in zip(v['measured'],anchor['measured']):
                need((a1['seed'],a1['policy'])==(b1['seed'],b1['policy']),'paired key')
                ds.append(dict(seed=a1['seed'],policy=a1['policy'],enemy=a1['enemy']-b1['enemy'],own=a1['own']-b1['own']))
            pairs.append(dict(id=ident,group=p['source_group'],action=v['action'],baseline=base,
                feature_difference=(np.asarray(v['features'])-np.asarray(anchor['features'])).tolist(),
                expert_difference=(np.asarray(v['expert_forecasts'])-np.asarray(anchor['expert_forecasts'])).tolist(),
                base_forecast_difference=(np.asarray(v['base_forecast'])-np.asarray(anchor['base_forecast'])).tolist(),
                paired_deltas=ds,mean_delta=[float(np.mean([d[k] for d in ds])) for k in ('enemy','own')]))
        print('NATIVE_EXPORT_ROOT',ident,len(samples),'/48',flush=True)
    need(len(samples)==48 and len(pairs)==36 and len({v['group'] for v in samples})==6,'export coverage')
    save(out/'roots.json',root_rows);save(out/'samples.json',samples);save(out/'pairs.json',pairs)
    np.savez_compressed(out/'native-pairs.npz',
        x=np.asarray([v['feature_difference'] for v in pairs],np.float64),
        experts=np.asarray([v['expert_difference'] for v in pairs],np.float64),
        base_delta=np.asarray([v['base_forecast_difference'] for v in pairs],np.float64),
        y=np.asarray([v['mean_delta'] for v in pairs],np.float64),
        root=np.asarray([v['id'] for v in pairs]),group=np.asarray([v['group'] for v in pairs]),
        action=np.asarray([v['action'] for v in pairs],np.int64),baseline=np.asarray([v['baseline'] for v in pairs],np.int64))
    rep.update(status='NATIVE_R1_DATA_READY',roots=12,groups=6,samples=48,pairs=36,continuations=384,
        labels='fraction of initial side quantity-value lost; enemy,own; alternative minus true baseline',
        split='development only; six initial-action trajectory groups of one B13 formation; no independent holdout',
        compatibility='native feature implementation recorded; do not combine Gym data without cross-backend schema and distribution verification')
def main():
    p=argparse.ArgumentParser()
    p.add_argument('--source',type=Path,default=DEFAULT)
    p.add_argument('--runtime',type=Path,default=ROOT/'programs/checkpoint-search-r1c-systemort-runtime')
    p.add_argument('--weights',type=Path,default=ROOT/'data/factions/castle/tactic002/20261225-215545-323811/candidate/B/weights.json')
    a=p.parse_args()
    stamp=time.strftime('%Y%m%d-%H%M%S')+'-'+str(__import__('os').getpid())
    out=ROOT/'diagnostics'/('native-r1-data-'+stamp);out.mkdir(parents=True,exist_ok=False)
    archive=ROOT/'archives'/('native-r1-data-'+stamp+'.tar.gz');archive.parent.mkdir(parents=True,exist_ok=True)
    rep=dict(status='FAILED_OR_PARTIAL',source=str(a.source),source_report_sha256=REPORT,new_battles=0,training=False,promotion=False)
    try:export(a,out,rep)
    except BaseException as e:rep['error']=repr(e);raise
    finally:
        save(out/'report.json',rep);files=sorted(out.iterdir());manifest={v.name:sha(v) for v in files}
        save(out/'manifest.json',manifest)
        with tarfile.open(archive,'x:gz') as f:
            for v in sorted(out.iterdir()):f.add(v,arcname=v.name)
        with tarfile.open(archive,'r:gz') as f:
            for name,h in manifest.items():need(hashlib.sha256(f.extractfile(name).read()).hexdigest()==h,'archive integrity')
        print('NATIVE_EXPORT',rep['status'],flush=True)
        print('SEND THIS FILE:',archive,flush=True);print('SHA256',sha(archive),flush=True)
if __name__=='__main__':main()
