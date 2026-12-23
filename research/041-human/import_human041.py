#!/usr/bin/env python3
"""Import Native039 games as observed positions, never counterfactual labels."""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path, PurePosixPath
import re
import tarfile
import tempfile
import fcntl

NAMES=('halberdier','marksman','royalGriffin','crusader','zealot','champion','archangel')
QTY=(100,70,50,30,20,10,5)
TYPES={5:2,6:0,7:1,8:3,9:4}
ACTION=re.compile(r"ACTION \{BattleAction: side '([01])', stackNumber '(\d+)', actionType '(\d+)', actionSubtype '(-?\d+)', target \{((?:\d+(?:@\d+)?,)*)\}\} valid=1")
STACK=re.compile(r'(\d+):([01]):core:(\w+):(\d+)@(-?\d+)')


def need(ok,msg):
    if not ok: raise ValueError(msg)


def digest(raw): return hashlib.sha256(raw).hexdigest()
def encoded(x): return json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def strict(raw):
    def pairs(xs):
        d=dict(xs);need(len(d)==len(xs),'duplicate JSON key');return d
    def bad(x): raise ValueError('nonfinite JSON: '+x)
    return json.loads(raw,object_pairs_hook=pairs,parse_constant=bad)


def read_archive(path):
    files={};total=0
    with tarfile.open(path,'r:gz') as tar:
        for m in tar:
            name=PurePosixPath(m.name)
            need(not name.is_absolute() and '..' not in name.parts,'unsafe archive name')
            if m.isdir(): continue
            need(m.isfile() and str(name) not in files,'nonregular or duplicate member')
            total+=m.size
            need(0<=m.size<=32*1024**2 and total<=256*1024**2,'archive size limit')
            files[str(name)]=tar.extractfile(m).read()
    return files


def parse_actions(raw):
    rows=[];prompt=None
    for line in raw.decode().splitlines():
        if line.startswith('PROMPT '):
            need(prompt is None,'unconsumed human prompt');prompt=int(line.split()[1]);continue
        need(line!='AUTO','automatic play')
        if not line.startswith('ACTION '): continue
        head,*parts=line.split(' | ');m=ACTION.fullmatch(head)
        need(m is not None,'unsupported or illegal recorded action')
        side,actor,kind,subtype=map(int,m.groups()[:4]);need(kind in TYPES and subtype==-1,'unsupported action type')
        targets=[v for v in m[5].split(',') if v];need(all(0<=int(v.split('@')[-1])<187 and ('@' not in v or 0<=int(v.split('@')[0])<14) for v in targets),'target range')
        stacks={}
        for item in parts:
            s=STACK.fullmatch(item);need(s is not None,'invalid stack record')
            uid,owner,creature,count,hexid=s.groups();uid=int(uid);owner=int(owner);count=int(count);hexid=int(hexid)
            need(0<=uid<14 and owner==uid//7 and creature==NAMES[uid%7] and 0<=count<=QTY[uid%7] and -1<=hexid<187 and uid not in stacks,'stack identity')
            stacks[uid]=dict(side=owner,slot=uid%7,creature=creature,count=count,hex=hexid)
        need(set(stacks)==set(range(14)) and actor in stacks and stacks[actor]['side']==side and stacks[actor]['count']>0,'pre-action stacks')
        need((side==0 and prompt==actor) or (side==1 and prompt is None),'human prompt mismatch')
        prompt=None
        rows.append(dict(step=len(rows)+1,side=side,actor=actor,type=TYPES[kind],native_type=kind,targets=targets,stacks=[stacks[i] for i in range(14)]))
    need(rows and prompt is None,'empty or incomplete journal')
    need([s['count'] for s in rows[0]['stacks']]==list(QTY)*2,'initial mirror counts')
    return rows


def inspect(path):
    f=read_archive(path);r=strict(f['report.json']);case=r['source_case']
    need(re.fullmatch(r'B\d+',case) is not None,'case identity')
    need(r['status']=='NATIVE_EXPERIMENT_COMPLETE' and r['engine']=='5f7a0bc-native' and r['exit_code']==0 and r['training'] is False and r['fallback'] is False and all(r[k] is True for k in ('initial_proof','result_present','manual','model_unchanged')),'incomplete or incompatible battle')
    need(re.fullmatch(r'[a-f0-9]{64}',r['model_sha256']) is not None,'model hash')
    rows=parse_actions(f['battle/actions.txt']);proof=[list(map(int,l.split())) for l in f['battle/castle-initial.txt'].decode().splitlines()]
    need(len(proof)==7 and [x[:2] for x in proof]==[[i,q] for i,q in enumerate(QTY)],'initial proof')
    decisions=[strict(l) for l in f['bridge/decisions.jsonl'].splitlines()];ai=[x for x in rows if x['side']==1]
    need(len(ai)==len(decisions)==r['model_decisions'],'AI journal coverage')
    refs={};graph_actions=0
    for serial,(d,row) in enumerate(zip(decisions,ai),1):
        reqfile=f'bridge/request-{serial}.json';raw=f[reqfile];req=strict(raw);g=req['graph'];ids=g['active_action_ids'];types=req['action_types']
        need(d['serial']==req['serial']==serial and d['history']==row['step']-1 and req['side']==1 and d['actor']==f"1:{row['actor']%7}" and d['action']['actor']==d['actor'] and d['action']['type']==row['type'],'AI action identity')
        need(digest(raw)==d['request_sha256'] and d['round']==req['round'] and d['values']==req['values'],'request evidence')
        need(ids and all(type(a) is int and 0<=a<len(g['nodes']['Action']) for a in ids) and len(ids)==len(set(ids)) and set(types)=={str(a) for a in ids} and all(type(v) is int and 0<=v<=4 for v in types.values()),'legal action list')
        need(d['chosen'] in ids and types[str(d['chosen'])]==row['type'] and int(f[f'bridge/reply-{serial}.txt'])==d['chosen'],'recorded choice legality')
        values=req['creature_values'];need(len(values)==7 and all(type(v) is int and v>0 for v in values),'creature values')
        total=2*sum(q*v for q,v in zip(QTY,values));need(req['start_total']==total,'value scale')
        computed=[1000*sum(s['count']*values[s['slot']] for s in row['stacks'] if s['side']==side)//total for side in (0,1)]
        need(req['values']==computed,'value mismatch')
        widths={'Global':10,'Player':10,'Unit':35,'Hex':34,'Action':7}
        need(set(g['nodes'])==set(widths),'graph schema')
        for k,w in widths.items():
            need(all(len(v)==w and all(type(x) in (int,float) and math.isfinite(x) for x in v) for v in g['nodes'][k]),'graph node width/value')
        graph_actions+=len(ids)
        refs[row['step']]=dict(request=reqfile,request_sha256=digest(raw),render=f'bridge/render-{serial}.txt',chosen=d['chosen'],legal_ids=ids,action_types=types,round=req['round'])
        need(refs[row['step']]['render'] in f,'renderer missing')
    result=f[f'battle/{case}.result'];winner=int(result.splitlines()[0].split()[0]);need(winner in (0,1),'winner field')
    packet=f['battle/input.packet'];args=f['battle/input.args'];attempt=strict(f['battle/attempt.json']);need(attempt['case']==case and attempt['packet']==digest(packet),'input packet hash')
    identity=digest(encoded(dict(engine=r['engine'],model=r['model_sha256'],packet=digest(packet),args=digest(args),journal=digest(f['battle/actions.txt']),requests=[v['request_sha256'] for v in refs.values()],result=digest(result))))
    for row in rows:
        row.update(battle_id=identity,snapshot_id=f"{identity}:{row['step']}",observation='native_graph' if row['side']==1 else 'partial_human',graph=refs.get(row['step']),status='NEEDS_REPLAY',trainable=False)
    summary=dict(battle_id=identity,source_case=case,model_sha256=r['model_sha256'],engine=r['engine'],winner_recorded=winner,positions=len(rows),human_positions=len(rows)-len(ai),ai_positions=len(ai),observed_legal_actions=graph_actions,replay_verified=0,training_labels=0,human_types=dict(Counter(x['type'] for x in rows if x['side']==0)),ai_types=dict(Counter(x['type'] for x in ai)))
    return summary,rows


def atomic(path,data):
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as t:
        tmp=Path(t.name);t.write(data);t.flush()
    tmp.replace(path)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',type=Path,required=True);p.add_argument('--archives',type=Path,nargs='+');a=p.parse_args()
    base=a.root.resolve()/'data/factions/castle/human041';base.mkdir(parents=True,exist_ok=True)
    sources=a.archives or [a.root/'archives'];paths=sorted({x for src in sources for x in (src.glob('castle-native039-*.tar.gz') if src.is_dir() else [src])})
    need(paths,'no Native039 archives')
    with (base/'import.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        accepted=[];rejected=[]
        for path in paths:
            try:
                s,rows=inspect(path);dest=base/'battles'/s['battle_id'];dest.mkdir(parents=True,exist_ok=True)
                raw=path.read_bytes();archive=dest/'original.tar.gz'
                if archive.exists(): need(inspect(archive)[0]==s,'stored archive differs')
                else: atomic(archive,raw)
                atomic(dest/'summary.json',encoded(s));atomic(dest/'snapshots.jsonl',b''.join(encoded(x)+b'\n' for x in rows))
                accepted.append(s['battle_id']);print('HUMAN041_IMPORTED',path.name,s['positions'],s['human_positions'],s['ai_positions'],flush=True)
            except (ValueError,KeyError,TypeError,IndexError,OSError,tarfile.TarError) as e:
                rejected.append(dict(file=path.name,error=str(e)));print('HUMAN041_REJECTED',path.name,str(e),flush=True)
        all_battles=[];queue=[]
        for dest in sorted((base/'battles').glob('*')) if (base/'battles').exists() else []:
            if not (dest/'summary.json').is_file(): continue
            s,rows=inspect(dest/'original.tar.gz');need(dest.name==s['battle_id'],'stored battle identity')
            all_battles.append(s)
            for row in rows:
                queue.append(dict(snapshot_id=row['snapshot_id'],battle_id=s['battle_id'],prefix_length=row['step']-1,side=row['side'],original_native_action={k:row[k] for k in ('actor','native_type','targets')},candidate_ids=row['graph']['legal_ids'] if row['graph'] else None,status='NEEDS_REPLAY',trainable=False))
        totals={k:sum(s[k] for s in all_battles) for k in ('positions','human_positions','ai_positions','observed_legal_actions','replay_verified','training_labels')}
        report=dict(schema=1,battles=all_battles,unique_battles=len(all_battles),imported_unique=len(set(accepted)),rejected=rejected,**totals)
        atomic(base/'queue.jsonl',b''.join(encoded(x)+b'\n' for x in queue));atomic(base/'report.json',encoded(report))
        print('HUMAN041_COMPLETE',json.dumps(report,ensure_ascii=False),flush=True)
    return int(bool(rejected) or not all_battles)


if __name__=='__main__': raise SystemExit(main())
