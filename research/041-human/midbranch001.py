#!/usr/bin/env python3
"""MIDBRANCH001: for lost defence-vs-RANGED battles, try other early decisions.

1. Control: replay each selected battle and require an identical result.
2. Branch: same seed and prefix, replace one decision, let the tactics finish.
Exploratory. Same seed means the winner of this search has seen the dice
(hindsight); any finding must be confirmed on other seeds. No training."""
import argparse,concurrent.futures as cf,io,json,os,subprocess,sys,tarfile,time
from pathlib import Path
import night056 as N
import snapshot001_worker as W
from import_human041 import atomic,encoded,digest,need
from prepare_roots_r1b import load,sha
HERE=Path(__file__).resolve().parent
# SF-GUARD002 run 20261227-151217: fresh-results.json
PIN='44088b30ae21be4084544f5d3997922e54908b70d6ab6ef295f964b4554b3672'
FILES=('job.json','result.json','cold-decisions.jsonl','tactic-audit.jsonl')
def save(p,z):atomic(p,encoded(z))

def launch(a,lane,j):
    if (lane/'receipt.json').exists():
        need(load(lane/'job.json')==j,'resume job identity')
        for f,h in load(lane/'receipt.json').items():need(sha(lane/f)==h,'resume hash '+f)
        return load(lane/'result.json')
    if lane.exists():
        q=a.out/'quarantine';q.mkdir(exist_ok=True);lane.rename(q/(lane.name+'-'+str(time.time_ns())))
    lane.mkdir(parents=True);save(lane/'job.json',j)
    cmd=['bwrap','--die-with-parent','--unshare-pid','--unshare-net','--ro-bind','/','/','--dev','/dev','--proc','/proc','--tmpfs','/tmp','--bind',str(lane),str(lane),'--',sys.executable,'-u',str(HERE/'midbranch001_worker.py')]
    for k,v in (('runtime',a.runtime),('weights',a.weights),('out',lane),('job',lane/'job.json')):cmd+=['--'+k,str(v)]
    with (lane/'worker.log').open('wb') as log:
        proc=subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,timeout=1400)
    need(proc.returncode==0,'worker failure '+str(lane))
    z=load(lane/'result.json');need(z['status']=='PASS','worker status')
    save(lane/'receipt.json',{f:sha(lane/f) for f in FILES})
    return z

def controls(a):
    need(sha(a.source/'fresh-results.json')==PIN,'source run pin')
    rows=load(a.source/'fresh-results.json')
    pool=sorted((z for z in rows if (z['attacker'],z['defender'])==('ranged','safe') and z['metrics']['1']['win']==0),key=lambda z:z['seed'])
    need(len(pool)>=a.seeds,'not enough lost battles')
    jobs=[]
    for z in pool[:a.seeds]:
        lane=Path(z['lane']);need(lane.is_relative_to(a.source),'source lane')
        j=load(lane/'job.json');N.validate(lane,j)
        jobs.append(dict(j,phase='mid_control',capture=False,mid=dict(source=str(lane),source_result_sha256=z['result_sha256'],
            side=1,max_round=a.max_round,alternatives=a.alternatives)))
    return jobs

def branches(a,control_jobs):
    jobs=[]
    for j in control_jobs:
        menu=load(a.out/'control'/f"s{j['seed']}"/'midmenu.json')
        for m in menu:
            for o in m['options']:
                iv=dict(step=m['step'],round=m['round'],actor=m['actor'],action=o['action'],role=o['role'],
                        replaced=m['chosen'],request_sha256=m['request_sha256'],detail=o['detail'])
                jobs.append(dict(j,phase='mid_branch',mid=dict(j['mid'],intervention=iv)))
    return jobs

def lane_of(a,j):
    iv=j['mid'].get('intervention')
    if iv is None:return a.out/'control'/f"s{j['seed']}"
    return a.out/'branch'/f"s{j['seed']}-d{iv['step']:03d}-a{iv['action']}"

def table(rows,base):
    out=[]
    for j,z in rows:
        iv=j['mid']['intervention'];m=z['metrics']['1'];b=base[j['seed']]['metrics']['1']
        out.append(dict(seed=j['seed'],step=iv['step'],round=iv['round'],actor=iv['actor'],role=iv['role'],
            action=iv['action'],detail=iv['detail'],win=m['win'],win_change=m['win']-b['win'],
            own_loss_change_pp=100*(m['own_loss']-b['own_loss']),enemy_loss_change_pp=100*(m['enemy_loss']-b['enemy_loss'])))
    return sorted(out,key=lambda r:(-r['win_change'],r['own_loss_change_pp']-r['enemy_loss_change_pp'],r['seed'],r['step']))

def pack(a):
    archive=a.archive;tmp=archive.with_name(archive.name+'.partial');manifest=[]
    with tarfile.open(tmp,'w:gz') as tar:
        def add(name,raw):
            info=tarfile.TarInfo(name);info.size=len(raw);tar.addfile(info,io.BytesIO(raw))
            manifest.append(dict(path=name,bytes=len(raw),sha256=digest(raw)))
        for p in sorted(a.out.rglob('*')):
            if not p.is_file() or p.is_symlink():continue
            rel=p.relative_to(a.out)
            if any(k in ('campaign','bridge','bootstrap-bridge','battle','quarantine') for k in rel.parts):continue
            if p.name in FILES+('midmenu.json','report.json','summary.json','code-ref.txt'):add(str(rel),p.read_bytes())
            elif p.name=='worker.log':add(str(rel),p.read_bytes()[-16000:])
        data=encoded(dict(files=manifest));info=tarfile.TarInfo('manifest.json');info.size=len(data);tar.addfile(info,io.BytesIO(data))
    tmp.rename(archive);print('ARCHIVE',archive,flush=True)

def main():
    p=argparse.ArgumentParser()
    for k in ('runtime','weights','source','out','archive'):p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--workers',type=int,default=12);p.add_argument('--seeds',type=int,default=2)
    p.add_argument('--max-round',type=int,default=2);p.add_argument('--alternatives',type=int,default=3)
    a=p.parse_args()
    need(1<=a.workers<=min(12,len(os.sched_getaffinity(0))),'worker limit')
    need(1<=a.seeds<=27 and a.alternatives>=1 and a.max_round>=0,'limits')
    a.out.mkdir(parents=True,exist_ok=True)
    code=subprocess.check_output(['git','-C',str(HERE),'rev-parse','HEAD']).decode().strip()
    if (a.out/'code-ref.txt').exists():need((a.out/'code-ref.txt').read_text().strip()==code,'code revision')
    else:atomic(a.out/'code-ref.txt',(code+'\n').encode())
    start=time.monotonic()
    report=dict(status='FAILED_OR_PARTIAL',stage='preflight',training=False,promotion=False,engine=W.ENGINE,model_sha256=W.B,
        settings=dict(seeds=a.seeds,max_round=a.max_round,alternatives=a.alternatives),errors=[])
    def checkpoint(stage):
        report.update(stage=stage,wall_seconds=time.monotonic()-start);save(a.out/'report.json',report)
    def run(jobs,phase):
        done=[];failed=0
        with cf.ThreadPoolExecutor(max_workers=a.workers) as ex:
            it=iter(jobs);pending={};stop=False
            def submit():
                try:j=next(it)
                except StopIteration:return
                pending[ex.submit(launch,a,lane_of(a,j),j)]=j
            for _ in range(a.workers):submit()
            while pending:
                ready,_=cf.wait(pending,return_when=cf.FIRST_COMPLETED)
                for f in ready:
                    j=pending.pop(f)
                    try:done.append((j,f.result()))
                    except Exception as e:
                        failed+=1;lane=lane_of(a,j);why=repr(e)
                        if (lane/'result.json').exists():why=load(lane/'result.json').get('error',why)
                        report['errors'].append(dict(lane=lane.name,error=why))
                try:N.resource(a)
                except Exception as e:report['stop_reason']=repr(e);stop=True
                checkpoint(phase)
                print('MIDBRANCH001',phase,len(done),'/',len(jobs),'failed',failed,flush=True)
                if not stop:
                    for _ in ready:submit()
        return done
    checkpoint('preflight')
    try:
        N.resource(a);W.inputs(a);W.adapted_cold()
        cj=controls(a)
        cr=run(cj,'control')
        need(len(cr)==len(cj),'control replay failed: stop, branches would be meaningless')
        base={j['seed']:z for j,z in cr}
        bj=branches(a,cj);report['planned_branches']=len(bj)
        br=run(bj,'branch')
        rows=table(br,base)
        wins=[r for r in rows if r['win_change']>0]
        save(a.out/'summary.json',dict(scope='hindsight search on the same seed; not evidence of a general rule',
            baseline={str(k):v['metrics']['1'] for k,v in base.items()},branches=rows,winning=wins))
        report.update(status='MIDBRANCH001_COMPLETE' if len(br)==len(bj) else 'MIDBRANCH001_COMPLETE_WITH_UNSUPPORTED',
            controls_identical=len(cr),branches=len(br),failed=len(bj)-len(br),winning_branches=len(wins))
        checkpoint('complete')
        print('TOP ALTERNATIVES (seed step actor role win own_loss_change_pp enemy_loss_change_pp)')
        for r in rows[:10]:print(r['seed'],r['step'],r['actor'],r['role'],r['win'],round(r['own_loss_change_pp'],2),round(r['enemy_loss_change_pp'],2))
        return 0
    except BaseException as e:report['error']=repr(e);checkpoint('partial');raise
    finally:pack(a)
if __name__=='__main__':sys.exit(main())
