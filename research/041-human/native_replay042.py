#!/usr/bin/env python3
"""Legacy observation replay pilot. No labels or training; original graph IDs only after exact request match."""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import signal
import subprocess as sp
import sys
import time
from replay042 import load
from import_human041 import read_archive, digest, encoded, atomic, need

ANCHOR = '\t\tstd::ofstream(training, std::ios::app) << "PROMPT " << stack->unitId() << std::endl;\n\tbattleInt->stackActivated(stack);'
HOOK = r'''
	if(const auto * replay = std::getenv("VCMI_REPLAY042_HUMAN"))
	{
		static std::ifstream moves(replay);
		auto fail = []() { logGlobal->error("REPLAY042_HUMAN_MISMATCH"); std::exit(87); };
		int actor, type, count, h[2] = {-1,-1};
		if(!(moves >> actor >> type >> count) || actor != static_cast<int>(stack->unitId()) ||
		   stack->unitSide() != BattleSide::ATTACKER || count < 0 || count > 2) fail();
		for(int i=0;i<count;++i) if(!(moves >> h[i]) || h[i]<0 || h[i]>=187) fail();
		BattleAction action;
		switch(type)
		{
		case 5: if(count!=1) fail(); action=BattleAction::makeMove(stack,BattleHex(static_cast<si16>(h[0]))); break;
		case 6: if(count!=0) fail(); action=BattleAction::makeWait(stack); break;
		case 7: if(count!=0) fail(); action=BattleAction::makeDefend(stack); break;
		case 8: if(count!=2) fail(); action=BattleAction::makeMeleeAttack(stack,BattleHex(static_cast<si16>(h[1])),BattleHex(static_cast<si16>(h[0]))); break;
		case 9: if(count!=1) fail(); action=BattleAction::makeRangedAttack(stack,BattleHex(static_cast<si16>(h[0]))); break;
		default: fail();
		}
		cb->battleMakeUnitAction(battleID,action);
		return;
	}
'''


def patch(source):
    need(source.count(ANCHOR)==1 and 'VCMI_REPLAY042_HUMAN' not in source,'unexpected human activation source')
    return source.replace(ANCHOR, ANCHOR.replace('\n\tbattleInt->stackActivated(stack);',HOOK+'\tbattleInt->stackActivated(stack);'),1)


def human_moves(plan):
    out=[]
    counts={5:1,6:0,7:0,8:2,9:1}
    for x in plan['steps']:
        if x['side']!=0:continue
        k=x['native_type'];ts=x['targets']
        need(k in counts and len(ts)==counts[k] and all(t.isdecimal() and 0<=int(t)<187 for t in ts),'unsupported human move')
        out.append(' '.join(map(str,[x['actor'],k,len(ts),*ts])))
    need(out,'no human decisions')
    return ('\n'.join(out)+'\n').encode()


def events(raw):
    # Ignore a line still being appended by the native logger.
    if raw and not raw.endswith(b'\n'): raw=raw[:raw.rfind(b'\n')+1]
    result=[]
    for line in raw.decode().splitlines():
        if line.startswith('ACTION '):
            head,*stacks=line.split(' | ')
            result.append(' | '.join([head,*sorted(stacks)]))
        elif line.startswith(('PROMPT ','HIT ','HUMAN ','STACK ')) or line=='AUTO':result.append(line)
    return result


def check_prefix(expected, observed):
    for i,(a,b) in enumerate(zip(expected,observed),1):
        if a!=b:raise ValueError(f'event {i} mismatch: expected {a!r}; observed {b!r}')
    need(len(observed)<=len(expected),'extra observed events')


def stop_group(proc):
    # Child created in its own session. Also drain any server left behind by the client.
    try:os.killpg(proc.pid,signal.SIGTERM)
    except ProcessLookupError:pass
    try:proc.wait(timeout=5)
    except sp.TimeoutExpired:
        try:os.killpg(proc.pid,signal.SIGKILL)
        except ProcessLookupError:pass
        proc.wait(timeout=5)
    try:os.killpg(proc.pid,signal.SIGKILL)
    except ProcessLookupError:pass


class ProcessAPI:
    def __getattr__(self,k):return getattr(sp,k)
    def Popen(self,*args,**kw):return sp.Popen(*args,start_new_session=True,**kw)


def run(root, binary, archive):
    plan=load(archive);f=read_archive(archive);expected=events(f['battle/actions.txt'])
    td=root/'trainer021';spec=importlib.util.spec_from_file_location('trainer021_original',td/'trainer.py')
    trainer=importlib.util.module_from_spec(spec);spec.loader.exec_module(trainer);trainer.sp=ProcessAPI()
    run=root/'castle-replay042'/trainer.stamp();run.mkdir(parents=True,mode=0o700)
    bridge=run/'bridge';bridge.mkdir();bp=run/'battle'
    (run/'human-moves.txt').write_bytes(human_moves(plan))
    (run/'plan.json').write_bytes(encoded(plan))
    # Same bin resources, separate executable name expected by trainer.start.
    launch=run/'bin';launch.mkdir()
    for item in binary.parent.iterdir():
        if item.name!='vcmiclient':(launch/item.name).symlink_to(item)
    (launch/'vcmiclient').symlink_to(binary)
    ai=[s for s in plan['steps'] if s['side']==1]
    proc=None;serial=1;seen=0;observed=[];last=time.monotonic();start=last
    report=dict(battle_id=plan['battle_id'],archive_sha256=digest(archive.read_bytes()),binary_sha256=digest(binary.read_bytes()),status='STARTING',training_labels=0,full_state_verified=False)
    print('REPLAY042_SESSION',run,flush=True)
    old={k:os.environ.get(k) for k in ('VCMI_CASTLE_NATIVE','VCMI_REPLAY042_HUMAN')}
    try:
        os.environ['VCMI_CASTLE_NATIVE']=str(bridge);os.environ['VCMI_REPLAY042_HUMAN']=str(run/'human-moves.txt')
        proc=trainer.start('B13','MMAI',bp,cases=td/'cases',b=launch)
        while True:
            now=time.monotonic();need(now-start<1800 and now-last<180,'replay timeout')
            if (bp/'actions.txt').is_file():
                current=events((bp/'actions.txt').read_bytes());check_prefix(expected,current)
                if current!=observed:observed=current;last=now
            req=bridge/f'request-{serial}.json'
            if req.is_file():
                need(serial<=len(ai),'extra AI request')
                step=ai[serial-1];raw=req.read_bytes()
                need(digest(raw)==step['ai_request_sha256'],f'AI request mismatch at step {step["step"]}, serial {serial}: expected {step["ai_request_sha256"]}, actual {digest(raw)}')
                if sum(x.startswith('ACTION ') for x in observed)<step['step']-1:
                    time.sleep(.025);continue
                need(sum(x.startswith('ACTION ') for x in observed)==step['step']-1,'AI action sequence mismatch')
                need((bp/'castle-initial.txt').read_bytes()==f['battle/castle-initial.txt'],'initial proof mismatch')
                q=json.loads(raw);need(q['serial']==serial and q['side']==1 and q['graph']['active_action_ids']==step['legal_ids'] and step['chosen'] in step['legal_ids'],'AI legal choice mismatch')
                atomic(bridge/f'reply-{serial}.txt',(str(step['chosen'])+'\n').encode());seen+=1;serial+=1;last=now
                print('REPLAY042_GRAPH_MATCH',step['step'],seen,'/',len(ai),flush=True)
            if proc.poll() is not None:break
            time.sleep(.025)
        observed=events((bp/'actions.txt').read_bytes());check_prefix(expected,observed)
        need(proc.returncode==0 and observed==expected and seen==len(ai),'incomplete replay')
        need((bp/'B13.result').read_bytes()==f['battle/B13.result'],'terminal result mismatch')
        report['status']='OBSERVATIONS_MATCH'
    except (OSError,ValueError,RuntimeError,KeyError,IndexError) as e:
        report.update(status='DIVERGED_OR_FAILED',error=str(e));print('REPLAY042_MISMATCH',str(e),flush=True)
    finally:
        if proc is not None:stop_group(proc)
        for k,v in old.items():
            if v is None:os.environ.pop(k,None)
            else:os.environ[k]=v
        report.update(graph_checks=seen,observed_actions=sum(x.startswith('ACTION ') for x in observed),expected_actions=len(plan['steps']))
        atomic(run/'report.json',encoded(report));print('REPLAY042_RESULT',json.dumps(report),flush=True)
    return int(report['status']!='OBSERVATIONS_MATCH')


def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='cmd',required=True)
    a=sub.add_parser('patch');a.add_argument('source',type=Path);a.add_argument('output',type=Path)
    a=sub.add_parser('run');a.add_argument('--root',type=Path,required=True);a.add_argument('--binary',type=Path,required=True);a.add_argument('--archive',type=Path,required=True)
    a=p.parse_args()
    if a.cmd=='patch':
        need(not a.output.exists(),'patch output already exists');a.output.write_text(patch(a.source.read_text()));return 0
    return run(a.root.resolve(),a.binary.resolve(),a.archive.resolve())


if __name__=='__main__':raise SystemExit(main())
