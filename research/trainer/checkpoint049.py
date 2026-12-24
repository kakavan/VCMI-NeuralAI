#!/usr/bin/env python3
"""Run the known replay with capture-only server and audit checkpoint receipts."""
import argparse
import re
import json
import os
from pathlib import Path
import shutil
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'041-human'))
from native_replay042 import run,events
from replay042 import load
from import_human041 import read_archive,need,digest,atomic,encoded

ARCHIVE_SHA='7290f33d5e1a8236113db802558edc57deb91d5f93fcf1b25b4eaff6640f590a'
BINARIES=('vcmiclient','vcmiserver','libvcmi.so')
SHADOW_STEPS={1,17,32,33,72}
HISTORY={17:[1],33:[17],72:[32,1,33]}
ACTION_SOURCES={1,17,32,33}
POST_FILES=('post-battle.bin','post-units.bin','post-randomizer.bin')
NEXT_FILES=('next-battle.bin','next-units.bin','next-randomizer.bin')

def audit_next(folder,current,source):
    p=folder/str(current)
    prefix=f'history-{source}-'
    reference=folder/str(source+1)
    observed=(p/(prefix+'next.txt')).read_text().split()
    wanted=(reference/'before.txt').read_text().splitlines()[0].split()
    need(len(observed)==3 and observed[:2]==wanted and int(observed[2])>0,
         f'next active/round mismatch {source}->{current}: {observed} vs {wanted}')
    hashes={}
    for name in NEXT_FILES:
        actual=(p/(prefix+name)).read_bytes()
        expected=(reference/name.removeprefix('next-')).read_bytes()
        need(0<len(expected)<=64*1024**2 and actual==expected,
             f'next-state bytes mismatch {source}->{current} {name}: {digest(actual)} != {digest(expected)}')
        hashes[name]=dict(bytes=len(actual),sha256=digest(actual))
    return dict(next_step=source+1,round=int(observed[0]),active=int(observed[1]),flow_packs=int(observed[2]),blobs=hashes)

CHAIN_FILES=tuple(f'{phase}-{kind}.bin' for phase in ('before','post','next') for kind in ('battle','units','randomizer'))

def audit_chain(p,prefix,source,expected,first):
    previous=first
    rows=[]
    for step in (2,3,4):
        sub=prefix+f'step-{step}-'
        meta=(p/(sub+'before.txt')).read_text().splitlines()
        need(len(meta)==16,'continuation before proof coverage')
        rnd,actor=map(int,meta[0].split())
        need((rnd,actor)==(previous['round'],previous['active']),'continuation actor/round continuity')
        proof={}
        for line in meta[2:]:
            uid,side,count,pos,first_hp,hp=map(int,line.split())
            need(uid not in proof and count>=0 and hp>=0 and first_hp>=0,'continuation unit proof')
            proof[uid]=(side,count,pos)
        need(set(proof)==set(range(14)) and proof[actor][1]>0,'continuation active unit')
        if source==1 and step==2:
            wanted=expected[1]
        else:
            wanted="{BattleAction: side '%s', stackNumber '%s', actionType '7', actionSubtype '-1', target {}}"%(proof[actor][0],actor)
        need(meta[1]==wanted,'continuation selected action')
        log=(p/(sub+'actions.txt')).read_bytes()
        actions=[l for l in events(log) if l.startswith('ACTION ')]
        need(len(actions)==1 and actions[0].split(' | ')[0]=='ACTION '+wanted+' valid=1','continuation action acceptance')
        need(stack_proof(actions[0])==proof,'continuation logged pre-state')
        blobs={}
        for name in CHAIN_FILES:
            data=(p/(sub+name)).read_bytes()
            need(0<len(data)<=64*1024**2,'continuation blob size')
            blobs[name]=dict(bytes=len(data),sha256=digest(data))
        for kind in ('battle','units','randomizer'):
            need(blobs[f'before-{kind}.bin']==previous['blobs'][f'next-{kind}.bin'],'continuation state discontinuity '+kind)
        need(blobs['before-units.bin']!=blobs['post-units.bin'],'continuation action did not change units')
        fields=list(map(int,(p/(sub+'next.txt')).read_text().split()))
        need(len(fields)==4 and rnd<=fields[0]<=rnd+1 and fields[1] in range(14) and min(fields[2:])>0,'continuation next decision')
        previous=dict(step=step,action=wanted,round=fields[0],active=fields[1],action_packs=fields[2],flow_packs=fields[3],blobs=blobs,action_log_sha256=digest(log))
        rows.append(previous)
    return rows

def audit_alternative(folder,current,source,variant,expected,stack_rows,stage_lines):
    p=folder/str(current)
    prefix=f'alternative-{source}-{variant}-'
    extra=['after_continuation_'+str(i)+' battle=1 units=1 proof=1 rng=1' for i in (2,3,4)]
    insertion=stage_lines.index('after_shadow_action battle=1 units=1 proof=1 rng=1')
    stages=stage_lines[:insertion]+extra+stage_lines[insertion:]
    need((p/(prefix+'shadow-stages.txt')).read_text().splitlines()==stages,'alternative isolation evidence')
    need((p/(prefix+'receipt.txt')).read_text()==f'HISTORY_MATCH {source} {current}\n','alternative reconstruction receipt')
    log=(p/(prefix+'actions.txt')).read_bytes()
    actions=[l for l in events(log) if l.startswith('ACTION ')]
    need(len(actions)==1,'alternative action count')
    m=re.fullmatch(r"\{BattleAction: side '([01])', stackNumber '(\d+)', actionType '([68])', actionSubtype '-?\d+', target \{[^}]*\}\}",expected[source-1])
    need(m is not None,'alternative source must be WAIT or MELEE')
    side,actor,_=m.groups()
    defend="{BattleAction: side '%s', stackNumber '%s', actionType '7', actionSubtype '-1', target {}}"%(side,actor)
    need(actions[0].split(' | ')[0]=='ACTION '+defend+' valid=1','alternative DEFEND acceptance')
    need(stack_proof(actions[0])==stack_rows[source-1],'alternative root observation mismatch')
    receipt=(p/(prefix+'execution.txt')).read_text()
    need(re.fullmatch(r'battle=[01] units=0 rng=[01] packs=[1-9]\d*\n',receipt) is not None,'alternative action evidence')
    next_fields=list(map(int,(p/(prefix+'next.txt')).read_text().split()))
    source_round,source_actor=map(int,(folder/str(source)/'before.txt').read_text().splitlines()[0].split())
    need(len(next_fields)==3 and source_round<=next_fields[0]<=source_round+1 and next_fields[1] in range(14) and next_fields[2]>0,'alternative flow evidence')
    need(source_actor==int(actor),'alternative active identity')
    blobs={}
    for name in POST_FILES+NEXT_FILES:
        data=(p/(prefix+name)).read_bytes()
        need(0<len(data)<=64*1024**2,'alternative blob size')
        blobs[name]=dict(bytes=len(data),sha256=digest(data))
    need((p/(prefix+'post-units.bin')).read_bytes()!=(folder/str(source)/'post-units.bin').read_bytes(),'alternative post-state must differ')
    need((p/(prefix+'next-units.bin')).read_bytes()!=(folder/str(source+1)/'units.bin').read_bytes(),'alternative next-state must differ')
    first=dict(source=source,action=defend,execution=receipt.strip(),round=next_fields[0],active=next_fields[1],flow_packs=next_fields[2],action_log_sha256=digest(log),blobs=blobs)
    first['continuation']=audit_chain(p,prefix,source,expected,first)
    return first

def verify_build(folder):
    pairs=[line.split() for line in (folder/'SHA256SUMS').read_text().splitlines()]
    need(len(pairs)==3 and all(len(p)==2 for p in pairs),'build manifest shape')
    expected={name:sha for sha,name in pairs}
    need(set(expected)==set(BINARIES),'build manifest coverage')
    actual={}
    for name in BINARIES:
        f=folder/name
        need(f.is_file() and not f.is_symlink(),'private binary identity')
        raw=f.read_bytes();actual[name]=digest(raw)
        need(actual[name]==expected[name],'build checksum mismatch '+name)
        if name!='libvcmi.so':need(b'VCMI_CHECKPOINT049_DIR\x00' in raw,'capture hook absent '+name)
        if name=='vcmiclient':need(b'VCMI_REPLAY042_HUMAN\x00' in raw,'replay hook absent')
    return actual

def stack_proof(line):
    out={}
    for token in line.split(' | ')[1:]:
        m=re.fullmatch(r'(\d+):([01]):core:\w+:(\d+)@(-?\d+)',token)
        need(m is not None,'archive stack row')
        uid,side,count,pos=map(int,m.groups())
        need(uid not in out,'duplicate archived stack')
        out[uid]=(side,count,pos)
    need(len(out)==14,'expected 14 castle stacks')
    return out

def audit(folder,expected,stack_rows):
    entries=list(folder.iterdir())
    actual={p.name for p in entries};wanted={str(i) for i in range(1,len(expected)+1)}
    need(actual==wanted,f'checkpoint coverage: actual {len(actual)}, expected {len(wanted)}, missing {sorted(wanted-actual)}, extra {sorted(actual-wanted)}')
    rows=[];alternative_refs={}
    for i,action in enumerate(expected,1):
        p=folder/str(i)
        need(p.is_dir() and not p.is_symlink(),'checkpoint directory')
        wanted={'battle.bin','randomizer.bin','units.bin','units.txt','before.txt','accepted.txt'}
        if i in SHADOW_STEPS:wanted.update(('world.bin','shadow.txt','shadow-stages.txt','derived.txt'))
        if i in ACTION_SOURCES:wanted.update(POST_FILES)
        for source in HISTORY.get(i,[]):
            wanted.update((f'history-{source}-shadow-stages.txt',f'history-{source}-receipt.txt',f'history-{source}-execution.txt'))
            wanted.update(f'history-{source}-{name}' for name in POST_FILES)
            wanted.add(f'history-{source}-actions.txt')
            wanted.add(f'history-{source}-next.txt')
            wanted.update(f'history-{source}-{name}' for name in NEXT_FILES)
            for variant in (1,2):
                prefix=f'alternative-{source}-{variant}-'
                wanted.update(prefix+name for name in POST_FILES+NEXT_FILES+('shadow-stages.txt','receipt.txt','execution.txt','actions.txt','next.txt'))
                for step in (2,3,4):
                    wanted.update(prefix+f'step-{step}-'+name for name in CHAIN_FILES+('before.txt','actions.txt','next.txt'))
        need({x.name for x in p.iterdir()}==wanted,'checkpoint contents')
        if i in SHADOW_STEPS:
            need((p/'shadow.txt').read_text()=='SHADOW_MATCH\n','shadow receipt')
            stages=('baseline','after_world_save','after_world_construct','after_world_load','after_battle_decode','after_local_init','after_unit_load','after_derived_checks','before_destroy','after_destroy')
            stage_lines=[x+' battle=1 units=1 proof=1 rng=1' for x in stages]
            need((p/'shadow-stages.txt').read_text().splitlines()==stage_lines,'shadow stage evidence')
            stats=[list(map(int,l.split())) for l in (p/'derived.txt').read_text().splitlines()]
            need(len(stats)==14 and all(len(x)==11 for x in stats) and {x[0] for x in stats}==set(range(14)),'derived proof shape')
            for source in HISTORY.get(i,[]):
                executed_stages=stage_lines[:-2]+['after_shadow_resolution battle=1 units=1 proof=1 rng=1','after_shadow_action battle=1 units=1 proof=1 rng=1']+stage_lines[-2:]
                need((p/f'history-{source}-shadow-stages.txt').read_text().splitlines()==executed_stages,'historical isolation evidence')
                need(re.fullmatch(r'battle=1 units=1 rng=1 packs=[1-9]\d*\n',(p/f'history-{source}-execution.txt').read_text()) is not None,'historical execution evidence')
                log=(p/f'history-{source}-actions.txt').read_bytes()
                shadow_actions=[l for l in events(log) if l.startswith('ACTION ')]
                need(len(shadow_actions)==1,'historical action log coverage')
                line=shadow_actions[0]
                need(line.split(' | ')[0][7:]==expected[source-1]+' valid=1','historical logged action mismatch')
                need(stack_proof(line)==stack_rows[source-1],'historical logged state mismatch')
                for name in POST_FILES:
                    actual_blob=(p/f'history-{source}-{name}').read_bytes()
                    reference=(folder/str(source)/name).read_bytes()
                    need(0<len(reference)<=64*1024**2 and actual_blob==reference,'historical action bytes '+str(source)+' '+name)
                need((p/f'history-{source}-receipt.txt').read_text()==f'HISTORY_MATCH {source} {i}\n','historical receipt')
        meta=(p/'before.txt').read_text().splitlines()
        need(len(meta)==2 and meta[1]==action,'native action mismatch '+str(i))
        need((p/'accepted.txt').read_text()=='1\n','rejected action '+str(i))
        rnd,active=map(int,meta[0].split())
        row=dict(step=i,round=rnd,active=active,action=action)
        observed={};health={}
        for line in (p/'units.txt').read_text().splitlines():
            uid,side,count,pos,first,hp=map(int,line.split())
            need(uid not in observed and count>=0 and hp>=0 and first>=0,'unit proof values')
            observed[uid]=(side,count,pos);health[uid]=(first,hp)
        need(observed==stack_rows[i-1],f'unit proof vs archive mismatch at {i}: {observed} != {stack_rows[i-1]}')
        row['units_observed']=len(observed);row['unit_health']=health
        for key in ('battle','randomizer','units')+(('world',) if i in SHADOW_STEPS else ()):
            f=p/(key+'.bin')
            need(f.is_file() and not f.is_symlink() and 0<f.stat().st_size<=64*1024**2,'checkpoint size')
            row[key]=dict(bytes=f.stat().st_size,sha256=digest(f.read_bytes()))
        if i in SHADOW_STEPS:
            row['derived_sha256']=digest((p/'derived.txt').read_bytes())
            row['history_sources']=HISTORY.get(i,[])
            for source in row['history_sources']:
                need(rows[source-1]['units']['sha256']!=row['units']['sha256'],'historical root distinctness')
        if i in ACTION_SOURCES:
            row['post_action']={name:dict(bytes=(p/name).stat().st_size,sha256=digest((p/name).read_bytes())) for name in POST_FILES}
            need(all(0<x['bytes']<=64*1024**2 for x in row['post_action'].values()),'post action blob size')
        if HISTORY.get(i):
            row['executions']=[dict(source=source,next_state=audit_next(folder,i,source),receipt=(p/f'history-{source}-execution.txt').read_text().strip(),action_log_sha256=digest((p/f'history-{source}-actions.txt').read_bytes()),
                post_action={name:dict(bytes=(p/f'history-{source}-{name}').stat().st_size,sha256=digest((p/f'history-{source}-{name}').read_bytes())) for name in POST_FILES})
                for source in HISTORY[i]]
        if HISTORY.get(i):
            row['alternatives']=[]
            for source in HISTORY[i]:
                a1=audit_alternative(folder,i,source,1,expected,stack_rows,executed_stages)
                a2=audit_alternative(folder,i,source,2,expected,stack_rows,executed_stages)
                need(a1==a2,f'alternative exact repeat mismatch {source}->{i}')
                if source in alternative_refs:
                    need(a1==alternative_refs[source],f'alternative cross-host mismatch {source}->{i}')
                alternative_refs[source]=a1
                row['alternatives'].append(dict(source=source,repeats=[a1,a2]))
        rows.append(row)
    need(len(alternative_refs)==4,'alternative distinct source coverage')
    need(rows[0]['units']['sha256']!=rows[16]['units']['sha256'],'known changing unit state not captured')
    return rows

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('root','bin','archive'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args();root=a.root.resolve();binary=a.bin.resolve()/'vcmiclient'
    need(digest(a.archive.read_bytes())==ARCHIVE_SHA,'approved archive identity')
    binaries=verify_build(binary.parent)
    plan=load(a.archive);files=read_archive(a.archive)
    actions=[l for l in events(files['battle/actions.txt']) if l.startswith('ACTION ')]
    expected=[l.split(' | ')[0][7:].removesuffix(' valid=1') for l in actions]
    stack_rows=[stack_proof(l) for l in actions]
    need(len(expected)==len(plan['steps'])==72,'expected action count')
    base=root/'castle-checkpoint049';base.mkdir(exist_ok=True)
    need(shutil.disk_usage(base).free>=5*1024**3,'disk reserve')
    session=base/(time.strftime('%Y%m%d-%H%M%S')+'-'+str(os.getpid()));session.mkdir(mode=0o700)
    folder=session/'snapshots';folder.mkdir()
    report=dict(status='FAILED_OR_INTERRUPTED',training_labels=0,battle_restore_verified=False,archive_sha256=ARCHIVE_SHA,binary_sha256=binaries)
    old=os.environ.get('VCMI_CHECKPOINT049_DIR')
    try:
        os.environ['VCMI_CHECKPOINT049_DIR']=str(folder)
        need(run(root,binary,a.archive.resolve())==0,'native replay observations diverged')
        rows=audit(folder,expected,stack_rows)
        report.update(status='CHAIN049_PASS',chain_verified=True,chain_length=4,chain_followup_actions=sum(len(rep['continuation']) for x in rows for a in x.get('alternatives',[]) for rep in a['repeats']),alternative_action_verified=True,alternative_repeats=sum(len(a['repeats']) for x in rows for a in x.get('alternatives',[])),alternative_sources=sorted({a['source'] for x in rows for a in x.get('alternatives',[])}),action_resolution_verified=True,flow_continuation_verified=True,flow_scope='five_nonterminal_single_action_to_next_decision_repeats',historical_action_repeats=sum(len(x.get('executions',[])) for x in rows),snapshots=len(rows),rows=rows,battle_bytes=sum(x['battle']['bytes'] for x in rows),randomizer_bytes=sum(x['randomizer']['bytes'] for x in rows),rng_roundtrip_per_snapshot=True,unit_detached_roundtrip_per_snapshot=True,units_bytes=sum(x['units']['bytes'] for x in rows),unit_observations=sum(x['units_observed'] for x in rows),shadow_steps=sorted(SHADOW_STEPS),shadow_restores=sum('world' in x for x in rows),world_bytes=sum(x['world']['bytes'] for x in rows if 'world' in x),history_restores=sum(len(x.get('history_sources',[])) for x in rows),history_pairs=[[source,x['step']] for x in rows for source in x.get('history_sources',[])])
    except Exception as e:
        report['error']=repr(e)
        raise
    finally:
        report['snapshot_entries']=sorted(x.name for x in folder.iterdir())
        if old is None:os.environ.pop('VCMI_CHECKPOINT049_DIR',None)
        else:os.environ['VCMI_CHECKPOINT049_DIR']=old
        atomic(session/'report.json',encoded(report))
        print('CHECKPOINT049_SUMMARY',session/'report.json',report['status'],flush=True)
    return 0
if __name__=='__main__':raise SystemExit(main())
