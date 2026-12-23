"""Conservative paired exam verdict; never treat a round limit as a victory."""
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import numpy as np


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read(path):
    return json.loads(Path(path).read_text())


def check_receipt(case, job, expected):
    """Verify process identity and immutable result before accepting a resumed case."""
    receipt=read(case/'lifecycle.json')
    require(receipt['job']==job and receipt['model_sha256']==expected,'exam receipt identity')
    st=receipt['lifecycle']
    require(st['returncode']==0 and not any(st[k] for k in ('timeout','leftover_group','forced_cleanup','group_present_after_cleanup')),'exam lifecycle')
    p=case/'battle/result.json'
    require(sha(p)==receipt['result_sha256'],'exam result hash')
    r=read(p)
    require(r['seed']==job['seed'] and r['players']==[job['left'],job['right']] and r['model_sha256']==expected,'exam result identity')
    require(r['status'] in ('COMPLETE','ROUND_LIMIT'),'exam result status')
    require(r['winner'] in (0,1) if r['status']=='COMPLETE' else r['winner'] is None,'exam winner')
    require(len(r['loss_pct'])==2 and all(np.isfinite(v) and 0<=v<=100 for v in r['loss_pct']),'exam loss range')
    return r


def paired_strength(rows, reference, interval):
    keys=lambda r:(r['candidate'],r['team'],r['opponent'],r['seed'],r['side'])
    index={keys(r):r for r in rows}
    require(len(index)==len(rows),'duplicate exam row')
    initial=defaultdict(set)
    for r in rows:initial[r['seed']].add(r['initial_sha256'])
    mismatches=sorted(s for s,v in initial.items() if len(v)!=1)
    result=[]
    for name in sorted({r['candidate'] for r in rows}-{reference}):
        for team in ('A','B'):
            enemy=defaultdict(list);own=defaultdict(list);all_pairs=0;caps=0
            for r in rows:
                if r['candidate']!=name or r['team']!=team:continue
                b=index[(reference,team,r['opponent'],r['seed'],r['side'])];all_pairs+=1
                if r['status']!='COMPLETE' or b['status']!='COMPLETE':caps+=1;continue
                enemy[r['seed']].append(r['enemy_loss']-b['enemy_loss'])
                own[r['seed']].append(r['own_loss']-b['own_loss'])
            record=dict(candidate=name,team=team,reference=reference,pairs=all_pairs,capped_pairs=caps,verdict='INCONCLUSIVE')
            if enemy:
                em,ec=interval(enemy);om,oc=interval(own)
                record.update(enemy_gain_pp=em,enemy_ci95=ec,own_loss_change_pp=om,own_ci95=oc,complete_pairs=all_pairs-caps,complete_seeds=len(enemy))
                if caps==0 and not mismatches and len(enemy)>=16:
                    equal=all(abs(v)<=1e-9 for seq in enemy.values() for v in seq)
                    if ec[0]>0 or (equal and oc[1]<0):record['verdict']='BETTER'
                    elif ec[1]<0 or (equal and oc[0]>0):record['verdict']='WORSE'
            result.append(record)
    return dict(initial_mismatch_seeds=mismatches,primary_comparisons=result,
                rule='Enemy loss first; own loss only if every paired enemy outcome equal. Require 16 seeds, identical initial hashes and no capped pairs. Exploratory paired bootstrap, not promotion.')
