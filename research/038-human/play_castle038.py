#!/usr/bin/env python3
"""Isolated browser trainer. Real VCMI Gym, exact exam policy, no training or promotion."""
import argparse
import fcntl
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import tarfile
import threading
import time

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'036-progress'))
import warmfit as W
from human_bridge import Bridge,atomic,read
from strength import check_receipt,sha
from castle_common import scenario,make_map,validate_records,validate_initial,KNOWLEDGE
from lesson_maps029 import BASE_SHA,private_map_dir,digest

MODELS={
    'g31b':(31,'B','0c471bc85ff9c0cbac2c7ac62a34c478faf4d49885fe05aef1feb03d8f2db1bd'),
    'g20a':(20,'A','4b3414160171844d3d564c645dfc79a5c1c88cdefcc7a7ea86767a6d1e60766a'),
    'g20b':(20,'B','2dab93a623d614b009f8cf554185103426e660da38703b687e4bebc51f1bdf84'),
    'warm-a':(None,'A','599817c90b418fc9e12e0a44936b3f6edaa1b27c0a6fcb8e7f59a7b12b837869')
}

def serve(run,port,token):
    bridge=Bridge(run)
    page=(HERE/'trainer.html').read_bytes()
    prefix='/'+token+'/'
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*a):pass
        def reply(self,code,body,kind='text/plain; charset=utf-8'):
            self.send_response(code)
            self.send_header('Content-Type',kind)
            self.send_header('Cache-Control','no-store')
            self.send_header('X-Content-Type-Options','nosniff')
            self.send_header('Referrer-Policy','no-referrer')
            self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'")
            self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
        def do_GET(self):
            if self.path==prefix:self.reply(200,page,'text/html; charset=utf-8')
            elif self.path==prefix+'state':
                self.reply(200,json.dumps(bridge.state(),ensure_ascii=False).encode(),'application/json; charset=utf-8')
            else:self.reply(404,b'Not found')
        def do_POST(self):
            if self.path!=prefix+'move' or self.headers.get('X-Castle-Token')!=token:
                self.reply(403,b'Forbidden');return
            try:
                n=int(self.headers.get('Content-Length','0'))
                W.require(0<n<=1024,'request size')
                v=json.loads(self.rfile.read(n))
                W.require(type(v) is dict and set(v)=={'turn','action'},'request schema')
                bridge.submit(v['turn'],v['action']);self.reply(200,b'OK')
            except (OSError,ValueError,TypeError,KeyError) as e:
                self.reply(409,str(e).encode())
    httpd=ThreadingHTTPServer(('127.0.0.1',port),Handler)
    threading.Thread(target=httpd.serve_forever,daemon=True).start()
    return httpd

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,required=True)
    p.add_argument('--candidate',choices=tuple(MODELS),default='g31b')
    p.add_argument('--human-side',type=int,choices=(0,1),default=0)
    p.add_argument('--seed',type=int,default=980001)
    p.add_argument('--port',type=int,default=8092)
    a=p.parse_args()
    W.require(980001<=a.seed<990001 and 1024<=a.port<=65535,'trainer seed/port')
    root=a.root.resolve();lab=root/'programs/vcmi-gym026';gym=lab/'src';vc=gym/'vcmi';binpath=vc/'rel/bin';data=(binpath/'data').resolve()
    engine=lab/'venv313/bin/python'
    W.require(data==vc/'data' and Path(sys.prefix).resolve()==(lab/'venv313').resolve(),'engine layout/venv')
    for path,ref in ((gym,'9cdfe841ba9aa6f72a9508ec0c2eafff97efd99b'),(vc,KNOWLEDGE['source_commit'])):
        W.require(subprocess.check_output(['git','-C',str(path),'rev-parse','HEAD'],text=True).strip()==ref,'source pin')
    W.require(digest(binpath/'libmlclient.so')=='9cfc966e21b7e8dff29b4258f2fc178bb28dd8b278575cbdaa170fc30dceba93','engine pin')
    W.require(subprocess.check_output(['git','-C',str(vc),'hash-object',KNOWLEDGE['source_path']],text=True).strip()==KNOWLEDGE['source_blob'],'creature pin')
    source=gym/'maps/gym/ml-mini.vmap';W.require(digest(source)==BASE_SHA,'map pin')
    bwrap=shutil.which('bwrap');W.require(bwrap is not None,'bubblewrap missing')
    import castle_pilot011 as P
    F,L=P.F,P.L
    generation,team,expected=MODELS[a.candidate]
    state=W.state_dir(root)
    weight=(W.generation_weights(state,generation,team) if generation is not None else
            W.out_dir(root)/'candidates/castle-r1-warm-G0031'/team/'weights.json')
    W.require(W.T.digest(weight)==expected,'model differs from exam')
    base=root/'data/factions/castle/human038';base.mkdir(parents=True,exist_ok=True)
    with (base/'trainer.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        run=base/(time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+'-'+str(os.getpid()))
        run.mkdir()
        original=F.inventory(data)
        size=sum(v.get('size',0) for v in original.values())
        W.require(shutil.disk_usage(run).free>100*1024**3+size,'need 100 GiB disk reserve and one private slot')
        slot=run/'private-data'
        print('HUMAN_SESSION',run,flush=True)
        subprocess.run(['cp','-a','--reflink=auto',str(data),str(slot)],check=True)
        m=run/'castle.vmap';sc=scenario();sc['map_sha256']=make_map(source,m,sc)
        shutil.copy2(m,private_map_dir(slot)/'ml-mini.vmap')
        model=run/'weights.json';shutil.copy2(weight,model)
        W.require(W.T.digest(model)==expected,'model copy hash')
        specs=['human','human'];specs[1-a.human_side]='model:'+str(model)
        job=dict(seed=a.seed,left=specs[0],right=specs[1])
        hashes={str(1-a.human_side):expected}
        task=subprocess.check_output(['git','-C',str(HERE),'rev-parse','HEAD'],text=True).strip()
        atomic(run/'manifest.json',dict(task_commit=task,candidate=a.candidate,model_sha256=expected,human_side=a.human_side,seed=a.seed,scenario=sc,players=specs,training=False))
        atomic(run/'state.json',dict(status='boot',message='Запускается VCMI Gym'))
        token=secrets.token_urlsafe(24)
        httpd=serve(run,a.port,token)
        print(f'HUMAN_OPEN http://127.0.0.1:{a.port}/{token}/',flush=True)
        try:
            env=F.env_for(run,binpath,gym)
            env['PYTHONPATH']=str(P.AUDIT)+':'+env.get('PYTHONPATH','')
            cmd=F.command(bwrap,data,slot,run,[str(engine),'-u',str(HERE/'human_dual.py'),'--out',str(run/'battle'),'--seed',str(a.seed),'--left',specs[0],'--right',specs[1]])
            st=L.invoke(cmd,env,run/'process.log',timeout=None)
            atomic(run/'process-lifecycle.json',st)
            W.require(st['returncode']==0 and not any(st[k] for k in ('timeout','leftover_group','forced_cleanup','group_present_after_cleanup')),'native lifecycle failure; see process.log')
            bp=run/'battle';result=bp/'result.json'
            atomic(run/'lifecycle.json',dict(job=job,model_sha256=hashes,result_sha256=sha(result),journal_sha256=sha(bp/'decisions.jsonl'),lifecycle=st))
            r=check_receipt(run,job,hashes)
            rows=[json.loads(line) for line in (bp/'decisions.jsonl').read_text().splitlines()]
            validate_initial(rows[0])
            W.require(all(v['chosen'] in v['legal_ids'] and v['policy']==specs[v['side']] for v in rows),'journal legality')
            import gzip
            for v in rows:
                with gzip.open(bp/f'graph-{v["turn"]:04d}.json.gz','rb') as f:raw=f.read()
                W.require(hashlib.sha256(raw).hexdigest()==v['graph_sha256'],'graph hash')
            if r['status']=='COMPLETE':
                ends={s:read(bp/f'terminal-{s}.json') for s in (0,1)}
                for s in ends:
                    with gzip.open(bp/f'terminal-{s}-graph.json.gz','rb') as f:raw=f.read()
                    W.require(hashlib.sha256(raw).hexdigest()==ends[s]['graph_sha256'],'terminal graph')
                W.require(all(r[k]==v for k,v in validate_records(rows,ends).items()),'terminal result')
            else:
                with gzip.open(bp/'round-limit-graph.json.gz','rb') as f:raw=f.read()
                W.require(hashlib.sha256(raw).hexdigest()==r['graph_sha256'] and r['round']>=r['max_rounds'] and len(rows)==r['decisions'],'round cap')
                W.require(r['initial_values']==rows[0]['values'] and r['loss_pct']==[100*(x-y)/x for x,y in zip(r['initial_values'],r['final_values'])],'round cap losses')
            W.require(F.inventory(data)==original and W.T.digest(weight)==W.T.digest(model)==expected,'original data/model changed')
            report=dict(manifest=read(run/'manifest.json'),result=r,verified=True,training=False,result_sha256=sha(result),journal_sha256=sha(bp/'decisions.jsonl'))
            atomic(run/'report.json',report)
            archives=root/'archives';archives.mkdir(exist_ok=True)
            archive=archives/f'castle-human038-{run.name}.tar.gz';tmp=archive.with_suffix('.tmp')
            with tarfile.open(tmp,'w:gz') as tar:
                for name in ('manifest.json','report.json','process.log','process-lifecycle.json','lifecycle.json','castle.vmap','battle'):
                    tar.add(run/name,arcname=name)
            tmp.replace(archive)
            shutil.rmtree(slot)
            message=('Победа человека' if r['winner']==a.human_side else 'Победа нейросети' if r['winner'] is not None else 'Лимит раундов — без победителя')
            message+=f' · потери человека {r["loss_pct"][a.human_side]:.1f}% · потери ИИ {r["loss_pct"][1-a.human_side]:.1f}%'
            atomic(run/'state.json',dict(status='complete',message=message,archive=str(archive),result=r))
            print('HUMAN_RESULT',message,flush=True);print('HUMAN_ARCHIVE',archive,sha(archive),flush=True)
            try:input('Enter — закрыть тренажёр (результат сохранён). ')
            except EOFError:pass
        except BaseException as e:
            atomic(run/'state.json',dict(status='error',message=str(e)))
            print('HUMAN_FAILED',run,repr(e),flush=True)
            raise
        finally:
            httpd.shutdown();httpd.server_close()

if __name__=='__main__':main()
