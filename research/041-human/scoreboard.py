#!/usr/bin/env python3
"""SCOREBOARD: fixed development table for H1 and B. No training, no promotion.

Battles are played by the unchanged NIGHT056 worker. Battles NIGHT056 stage A
already finished (same cell, same seed, same job) are reused, not replayed.
"""
import argparse,concurrent.futures as cf,os,sys,time
from pathlib import Path
import numpy as np
import snapshot001_worker as W
import night056 as N
from night056_stats import OLD,VARIANTS,A_SEEDS,cells
from import_human041 import atomic,encoded,need
from prepare_roots_r1b import load,sha

SEEDS=A_SEEDS                       # fixed development seeds; never an exam
NAMES={'H1':'ranged','B':'base'}
BASE_CELLS=cells(tuple(NAMES.values()))
def key(z):return (z['attacker'],z['defender'],z['seed'])
def seat(policy,side,opponent):return (policy,opponent) if side==0 else (opponent,policy)

def night_lanes(night):
    """Finished, hash-verified NIGHT056 stage A lanes keyed by (att,dfn,seed)."""
    if night is None or not (night/'A-plan.json').is_file():return {}
    out={}
    for j in load(night/'A-plan.json'):
        lane=night/'A'/N.name(j)
        if (lane/'receipt-night056.json').is_file():out[key(j)]=(lane,j)
    return out
def pick_night(base):
    """The NIGHT056 run directory holding the most finished stage A battles."""
    if base is None or not base.is_dir():return None
    count=lambda d:sum(1 for _ in (d/'A').glob('*/receipt-night056.json'))
    runs=[d for d in base.iterdir() if (d/'A-plan.json').is_file() and count(d)]
    return max(runs,key=lambda d:(count(d),d.name)) if runs else None

def table(rows,seeds=SEEDS,draws=4000):
    idx={key(z):z for z in rows}
    need(len(idx)==len(rows),'duplicate battle')
    boot=np.random.default_rng(20261227).integers(0,len(seeds),(draws,len(seeds)))
    names=dict(NAMES)
    for v in VARIANTS:
        if all((*c,s) in idx for c in cells((v,)) for s in seeds):names[v.upper()]=v
    out=[]
    for label,policy in names.items():
        for side in (0,1):
            for opp in OLD:
                got=[idx.get((*seat(policy,side,opp),s)) for s in seeds]
                row=dict(policy=label,side=side,opponent=opp,battles=sum(z is not None for z in got),complete=all(got))
                if not row['complete']:out.append(row);continue
                m={k:100*np.array([z['metrics'][str(side)][k] for z in got],float)
                   for k in ('win','own_loss','enemy_loss','own_shooter_remaining')}
                row.update(wins=int(round(m['win'].sum()/100)),
                    **{k:float(m[k].mean()) for k in ('own_loss','enemy_loss','own_shooter_remaining')})
                ref=[idx.get((*seat('ranged',side,opp),s)) for s in seeds]
                if label!='H1' and all(ref):
                    need(all(x['pre_action_rng']==y['pre_action_rng'] for x,y in zip(ref,got)),'paired seeds')
                    for k in ('own_loss','enemy_loss'):
                        d=m[k]-100*np.array([z['metrics'][str(side)][k] for z in ref],float)
                        lo,hi=np.quantile(d[boot].mean(1),[.025,.975])
                        row['vs_h1_'+k]=dict(mean=float(d.mean()),ci95=[float(lo),float(hi)])
                out.append(row)
    return out
def markdown(t,seeds=SEEDS):
    lines=['# Табло разработки','',f'Seed {seeds[0]}..{seeds[-1]}, по {len(seeds)} боёв на клетку. Это не экзамен.','',
        '| Кто | Роль | Соперник | Победы | Свои потери % | Потери врага % | Стрелки % | Свои потери к H1, п.п. |',
        '|---|---|---|---:|---:|---:|---:|---|']
    for r in t:
        head=f"| {r['policy']} | {('атака','защита')[r['side']]} | {r['opponent'].upper()} |"
        if not r['complete']:lines.append(head+f" нет данных ({r['battles']}/{len(seeds)}) | | | | |");continue
        d=r.get('vs_h1_own_loss')
        delta=f"{d['mean']:+.2f} [{d['ci95'][0]:+.2f}; {d['ci95'][1]:+.2f}]" if d else '—'
        lines.append(head+f" {r['wins']}/{len(seeds)} | {r['own_loss']:.1f} | {r['enemy_loss']:.1f} | {r['own_shooter_remaining']:.1f} | {delta} |")
    return '\n'.join(lines)+'\n'

def main():
    p=argparse.ArgumentParser()
    for k in ('runtime','weights','previous','out'):p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--night',type=Path);p.add_argument('--night-base',type=Path)
    p.add_argument('--workers',type=int,default=12);a=p.parse_args()
    need(1<=a.workers<=min(12,len(os.sched_getaffinity(0))),'worker limit')
    a.out.mkdir(parents=True,exist_ok=True);start=time.monotonic()
    report=dict(status='FAILED_OR_PARTIAL',training=False,promotion=False,engine=W.ENGINE,model_sha256=W.B,
        seeds=list(SEEDS),workers=a.workers,errors=[])
    def checkpoint(stage):
        report['stage']=stage;report['wall_seconds']=time.monotonic()-start;atomic(a.out/'report.json',encoded(report))
    checkpoint('preflight')
    try:
        N.resource(a);W.inputs(a);W.adapted_cold()
        _,template=N.prepare(a)
        jobs=N.schedule(a,template,'S',BASE_CELLS,SEEDS)
        night=a.night or pick_night(a.night_base)
        lanes=night_lanes(night);rows=[];todo=[];imported=[]
        def reuse(lane,j):
            z=N.validate(lane,j);rows.append(z);imported.append(dict(lane=str(lane),result_sha256=z['result_sha256']))
        for j in jobs:
            old=lanes.get(key(j))
            # Reuse only if NIGHT056 ran exactly this job (phase label aside).
            if old and dict(old[1],phase='S')==j:reuse(*old)
            else:todo.append(j)
        # H2 variants are shown only when NIGHT056 already played them in full.
        for v in VARIANTS:
            want=[(*c,s) for c in cells((v,)) if c not in BASE_CELLS for s in SEEDS]
            if all(k in lanes for k in want):
                for k in want:
                    if not any(key(z)==k for z in rows):reuse(*lanes[k])
        report.update(night_run=str(night) if night else None,
            night_code=(night/'code-ref.txt').read_text().strip() if night and (night/'code-ref.txt').is_file() else None,
            imported=len(imported),planned=len(todo))
        atomic(a.out/'imported.json',encoded(imported))
        print('SCOREBOARD_PLAN reuse',len(imported),'play',len(todo),'night',night,flush=True)
        def pool(items,label):
            done=[];errors=[];stop=False
            with cf.ThreadPoolExecutor(max_workers=a.workers) as ex:
                it=iter(items);pending={}
                def submit():
                    try:j=next(it)
                    except StopIteration:return
                    pending[ex.submit(N.launch,a,j)]=j
                for _ in range(a.workers):submit()
                while pending:
                    ready,_=cf.wait(pending,return_when=cf.FIRST_COMPLETED)
                    for f in ready:
                        j=pending.pop(f)
                        try:done.append(f.result())
                        except Exception as e:
                            errors.append(dict(job=j,error=repr(e)));report['errors'].append(errors[-1])
                    checkpoint(label)
                    print('SCOREBOARD_PROGRESS',label,len(done),'/',len(items),'errors',len(errors),flush=True)
                    counts={}
                    for e in errors:
                        k=(e['job']['attacker'],e['job']['defender']);counts[k]=counts.get(k,0)+1
                    if errors and (len(errors)>max(1,int(len(items)*.005)) or max(counts.values())>=2):stop=True
                    try:N.resource(a)
                    except Exception as e:report['stop_reason']=repr(e);stop=True
                    if not stop:
                        for _ in ready:submit()
            return done,len(done)==len(items)
        played,full=pool(todo,'S');rows+=played
        atomic(a.out/'results.json',encoded(sorted(rows,key=key)))
        t=table(rows);atomic(a.out/'scoreboard.json',encoded(t))
        atomic(a.out/'SCOREBOARD.md',markdown(t).encode())
        need(full,'incomplete schedule; resume after inspection')
        # "Ready" gate of roadmap stage 0: the same job gives the same decisions.
        first={key(z):z for z in rows if z['seed']==SEEDS[0]}
        again=[dict(j,phase='repeat',capture=False) for j in jobs if j['seed']==SEEDS[0]]
        repeat,full=pool(again,'repeat')
        need(full,'incomplete repeat')
        bad=[list(key(z)) for z in repeat if any(z[k]!=first[key(z)][k] for k in N.SAME)]
        report['repeat']=dict(battles=len(repeat),mismatch=bad)
        need(not bad,'repeat mismatch '+str(bad))
        need(all(r['complete'] for r in t),'incomplete table')
        report['status']='SCOREBOARD_PASS';return 0
    except BaseException as e:report['error']=repr(e);raise
    finally:
        checkpoint('complete' if report['status']=='SCOREBOARD_PASS' else 'partial')
        print('SCOREBOARD_SUMMARY',report['status'],flush=True)
if __name__=='__main__':sys.exit(main())
