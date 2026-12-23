#!/usr/bin/env python3
"""One exam battle. Derived from 035-castle/castle_dual011.py; same native lifecycle.

Each side is 'attack_first', 'retaliation_aware' or 'model:<weights.json>' (greedy, no exploration).
Writes only result.json and decisions.jsonl. Never produces training data.
"""
import argparse
import faulthandler
import gzip
import hashlib
import json
import os
from pathlib import Path
import threading
import traceback
import numpy as np
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'036-progress'))
import warmfit
from human_bridge import await_action
from castle_context011 import scene,board_rows
from castle_common import KNOWLEDGE
from vcmi_gym.envs.v15.vcmi_env import VcmiEnv
from vcmi_gym.envs.v15.pyconnector import COMBAT_RESULTS, MAX_ROUNDS
from castle_protocol import initial_observation, TerminalHandoff
from castle_team007 import matrix,forecasts,load as load_model,digest as model_digest
from castle_tactics007 import tactics
from canonical031 import normalize
from castle_common import ROWS,cells,validate_initial,validate_records,require
from tactical_policy028 import choose
from greedy import greedy

BASELINES=('attack_first','retaliation_aware')

def clean(x):
    if isinstance(x,np.ndarray):return clean(x.tolist())
    if isinstance(x,np.generic):return x.item()
    if hasattr(x,"_asdict"):return clean(x._asdict())
    if isinstance(x,dict):return {str(k):clean(v) for k,v in x.items()}
    if isinstance(x,(list,tuple)):return [clean(v) for v in x]
    return x

def encoded(x):
    return json.dumps(clean(x),sort_keys=True,separators=(",",":"),allow_nan=False).encode()

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--seed",type=int,required=True)
    p.add_argument("--left",required=True)
    p.add_argument("--right",required=True)
    a=p.parse_args()
    specs=(a.left,a.right);model={};model_sha={}
    for side,spec in enumerate(specs):
        if spec.startswith('model:'):
            model[side]=load_model(spec[6:]);model_sha[side]=model_digest(spec[6:])
        else:require(spec=='human','unknown player '+spec)
    require(len(model)==1 and specs.count('human')==1,'one human and one model required')
    out=a.out;out.mkdir(exist_ok=False)
    faulthandler.enable(all_threads=True)
    rows=[];lock=threading.Lock();handoff=TerminalHandoff()
    keep_alive=threading.Event() # never set: native objects live until os._exit
    def values(env,obs):
        nodes=env.Player.decode_many(obs["nodes"]["Player"])
        return [int(x.ARMY_VALUE_NOW_REL0) for x in sorted(nodes,key=lambda x:x.BATTLE_SIDE)]
    def loop(env,side):
        try:
            print("CASTLE_CONNECT_BEGIN",side,flush=True)
            obs=initial_observation(env)
            require(env.connector.side==side,"wrong environment side")
            print("CASTLE_CONNECT_OBSERVATION",side,flush=True)
            for n in range(1,501):
                ids=[int(x) for x in obs["active_action_ids"]]
                require(ids and len(ids)==len(set(ids)),"legal ids")
                require(all(0<=i<len(obs["nodes"]["Action"]) for i in ids),"action range")
                players=env.Player.decode_many(obs["nodes"]["Player"])
                require([int(x.BATTLE_SIDE) for x in players if x.IS_ACTIVE]==[side],"wrong active player")
                kind={i:int(v.ACTION_TYPE) for i,v in zip(ids,env.Action.decode_many(obs["nodes"]["Action"][ids]))}
                require(set(kind.values())<=set(range(5)),"unexpected action type")
                g=env.Global.decode_one(obs["nodes"]["Global"][0])
                require(g.BATTLE_WINNER==COMBAT_RESULTS['NONE'] and g.BATTLE_ROUND<MAX_ROUNDS,'unexpected terminal before action')
                text=env.connector.render()
                payload=encoded(obs)
                row={"side":side,"local_step":n,"round":int(g.BATTLE_ROUND),"policy":specs[side],
                     "legal_ids":ids,"action_types":{str(k):v for k,v in kind.items()},"chosen":-1,
                     "values":values(env,obs),"slots":{k:cells(text,k) for k in ROWS},
                     "graph_sha256":hashlib.sha256(payload).hexdigest(),
                     "canonical_sha256":hashlib.sha256(normalize(payload)).hexdigest()}
                scores=None;tactical=None
                if side in model:
                    graph=json.loads(normalize(payload))
                    tactical=tactics(graph,row);row['tactical']=tactical.tolist()
                    scores=forecasts(matrix(graph,row),model[side])
                with lock:
                    row["turn"]=len(rows)+1
                    if not rows:validate_initial(row)
                    with gzip.open(out/f'graph-{row["turn"]:04d}.json.gz','xb') as f:f.write(payload)
                    (out/f'board-{row["turn"]:04d}.json').write_bytes(encoded(board_rows(text)))
                    if side in model:action=greedy(row,rows,scores,tactical)
                    else:
                        facts=scene(json.loads(normalize(payload)),row,board_rows(text),[x['upgrade'] for x in KNOWLEDGE['levels']],set(ids))
                        recent=[dict(turn=r['turn'],side=r['side'],action=r['chosen'],type=r['action_types'][str(r['chosen'])],values=r['values']) for r in rows[-8:]]
                        action=await_action(out.parent,row,facts,recent)
                    row.pop('tactical',None);row["chosen"]=int(action)
                    if not rows:validate_initial(row)
                    require(action in ids,"chosen action illegal")
                    with (out/"decisions.jsonl").open("a") as f:
                        f.write(encoded(row).decode()+"\n");f.flush();os.fsync(f.fileno())
                    rows.append(row)
                    if len(rows)==1 or len(rows)%20==0:print("CASTLE_TURN",len(rows),"side",side,"round",row["round"],flush=True)
                obs=env.filter_obs(env.connector.step(action))
                final=env.Global.decode_one(obs["nodes"]["Global"][0])
                term=final.BATTLE_WINNER!=COMBAT_RESULTS["NONE"]
                trunc=final.BATTLE_ROUND>=MAX_ROUNDS
                if trunc:
                    with lock:
                        # A round limit is an exam result (nobody wins), not a failure.
                        now=values(env,obs);first_values=rows[0]["values"]
                        raw=encoded(obs)
                        gp=out/"round-limit-graph.json.gz"
                        with gzip.open(gp,"xb") as f:f.write(raw)
                        with gp.open("rb") as f:os.fsync(f.fileno())
                        require({s:model_digest(specs[s][6:]) for s in model}==model_sha,"checkpoint changed during fight")
                        limit={"status":"ROUND_LIMIT","winner":None,"seed":a.seed,"players":list(specs),
                               "round":int(final.BATTLE_ROUND),"max_rounds":int(MAX_ROUNDS),
                               "graph_sha256":hashlib.sha256(raw).hexdigest(),"initial_values":first_values,"final_values":now,
                               "model_sha256":model_sha,"decisions":len(rows),
                               "loss_pct":[100*(x-y)/x for x,y in zip(first_values,now)]}
                        with (out/"result.json").open("xb") as f:
                            f.write(encoded(limit)+b"\n");f.flush();os.fsync(f.fileno())
                        os._exit(0)
                if term:
                    require(term and not trunc and final.BATTLE_WINNER in (0,1),"not a normal terminal battle")
                    require(len(obs["active_action_ids"])==0,"terminal legal actions")
                    raw=encoded(obs)
                    end={"side":side,"steps":n,"terminal":bool(term),"truncated":bool(trunc),
                         "winner":int(final.BATTLE_WINNER),"round":int(final.BATTLE_ROUND),"values":values(env,obs),
                         "graph_sha256":hashlib.sha256(raw).hexdigest()}
                    require(end["values"][1-end["winner"]]==0,"loser retains army value; reject retreat-like outcome")
                    def persist():
                        gp=out/f"terminal-{side}-graph.json.gz"
                        with gzip.open(gp,"xb") as f:f.write(raw)
                        with gp.open("rb") as f:os.fsync(f.fileno())
                        with (out/f"terminal-{side}.json").open("xb") as f:
                            f.write(encoded(end)+b"\n");f.flush();os.fsync(f.fileno())
                    first=handoff.record(side,end,persist)
                    print("CASTLE_TERMINAL",side,end["winner"],end["values"],"first",first,flush=True)
                    if first:
                        # BAI::battleEnd requires ACTION_RESET to release the first
                        # terminal callback. This is NOT a reset of an active battle.
                        # It blocks until a later observation; the process exits as
                        # soon as both terminal snapshots have been persisted.
                        print("CASTLE_TERMINAL_ACK",side,flush=True)
                        env.connector.reset()
                        raise RuntimeError("terminal acknowledgement unexpectedly returned")
                    # Do not unwind a VcmiEnv in either worker: its destructor
                    # calls close()/shutdown() on the shared native connector.
                    keep_alive.wait()
                    raise RuntimeError("unexpected worker release")
            raise RuntimeError("side step limit")
        except BaseException:
            traceback.print_exc()
            os._exit(1)
    args=dict(opponent="OTHER_ENV",mapname="gym/ml-mini.vmap",seed=a.seed,role="attacker",
              render_each_step=False,boot_timeout=90,vcmi_timeout=0,user_timeout=0,
              allow_invalid_actions=False,allow_retreat=False,random_heroes=0,random_armies=False,
              random_obstacles=0,random_terrain_chance=0,town_chance=0,warmachine_chance=0,
              creature_bank_chance=0,vcmi_stats_mode="disabled",mana_min=0,mana_max=0,
              random_primary_skills=0,tight_formation_chance=0,mirror_armies=False)
    main_env=VcmiEnv(**args)
    # Strong references in the parent and in each parked worker until os._exit.
    other_env=VcmiEnv(opponent="OTHER_ENV",main_env=main_env,allow_retreat=False,allow_invalid_actions=False,user_timeout=0,vcmi_timeout=0,boot_timeout=90)
    envs=(main_env,other_env)
    workers=[threading.Thread(target=loop,args=(env,side),daemon=True,name=f"castle-side-{side}") for side,env in enumerate(envs)]
    for thread in workers:thread.start()
    handoff.done.wait()
    print("CASTLE_BOTH_TERMINALS_PERSISTED",flush=True)
    require(all(t.is_alive() for t in workers),"worker exited before final validation")
    report=validate_records(rows,handoff.ends)
    require({s:model_digest(specs[s][6:]) for s in model}==model_sha,"checkpoint changed during fight")
    report.update(seed=a.seed,players=list(specs),model_sha256=model_sha,status="COMPLETE",training=False)
    with (out/"result.json").open("xb") as f:
        f.write(encoded(report)+b"\n");f.flush();os.fsync(f.fileno())
    fd=os.open(out,os.O_RDONLY | os.O_DIRECTORY)
    try:os.fsync(fd)
    finally:os.close(fd)
    print("EXAM_RESULT",encoded(report).decode(),flush=True)
    os._exit(0) # native teardown boundary already used in previous pilots

if __name__=="__main__":main()
