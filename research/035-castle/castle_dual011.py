#!/usr/bin/env python3
"""One native battle, two connected user environments, one ordered decision journal."""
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
from vcmi_gym.envs.v15.vcmi_env import VcmiEnv
from vcmi_gym.envs.v15.pyconnector import COMBAT_RESULTS, MAX_ROUNDS
from castle_protocol import initial_observation, TerminalHandoff
from castle_team007 import matrix,forecasts,load as load_model,digest as model_digest
from castle_policy007 import decision
from castle_tactics007 import tactics
from castle_context011 import board_rows
from castle_round007 import write_limit
from canonical031 import normalize
from castle_replay003 import replay_action
from castle_common import ROWS,cells,validate_initial,validate_records,POLICIES,require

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
    p.add_argument("--left",choices=("A","B"),required=True)
    p.add_argument("--right",choices=("A","B"),required=True)
    p.add_argument('--reference',type=Path)
    p.add_argument('--turn',type=int)
    p.add_argument('--action',type=int)
    p.add_argument('--model-a',type=Path,required=True)
    p.add_argument('--model-b',type=Path,required=True)
    a=p.parse_args()
    require({a.left,a.right}=={'A','B'},'two different teams')
    paths={'A':a.model_a,'B':a.model_b}
    model={k:load_model(v) for k,v in paths.items()}
    model_sha={k:model_digest(v) for k,v in paths.items()}
    require(model_sha['A']!=model_sha['B'],'identical team weights')
    require((a.reference is None and a.turn is None and a.action is None) or (a.reference is not None and a.turn is not None and a.turn>=1 and a.action is not None),'branch args')
    reference=[json.loads(line) for line in a.reference.read_text().splitlines()] if a.reference else None
    out=a.out;out.mkdir(exist_ok=False)
    faulthandler.enable(all_threads=True)
    rows=[];lock=threading.Lock();handoff=TerminalHandoff()
    keep_alive=threading.Event() # never set: native objects live until os._exit
    policies=(a.left,a.right)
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
                action=ids[0] # replaced by the coordinator before execution
                row={"side":side,"local_step":n,"round":int(g.BATTLE_ROUND),"policy":policies[side],
                     "legal_ids":ids,"action_types":{str(k):v for k,v in kind.items()},"chosen":int(action),
                     "values":values(env,obs),"slots":{k:cells(text,k) for k in ROWS},
                     "graph_sha256":hashlib.sha256(payload).hexdigest(),
                     "canonical_sha256":hashlib.sha256(normalize(payload)).hexdigest()}
                graph=json.loads(normalize(payload))
                row['tactical']=tactics(graph,row).tolist()
                scores=forecasts(matrix(graph,row),model[policies[side]]).tolist()
                with lock:
                    row["turn"]=len(rows)+1
                    action,explore,guard,guide=decision(row,rows,a.seed,scores)
                    row.update(chosen=action,policy_choice=action,explore=explore,inactivity_guard=guard,tactic_guide=guide,forecast=scores,model_sha256=model_sha[policies[side]])
                    if reference is not None:
                        action=replay_action(row,reference,a.turn,a.action)
                        row["chosen"]=int(action)
                    if not rows:validate_initial(row)
                    require(action in ids,"chosen action illegal")
                    graphfile=out/f"graph-{row['turn']:04d}.json.gz"
                    with gzip.open(graphfile,"wb") as f:f.write(payload)
                    if reference is None:
                        (out/f"board-{row['turn']:04d}.json").write_bytes(encoded(board_rows(text)))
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
                        write_limit(out,encoded(obs),int(final.BATTLE_ROUND),int(final.BATTLE_WINNER),side,a.seed,model_sha,len(rows),MAX_ROUNDS)
                        print('CASTLE_ROUND_LIMIT',side,int(final.BATTLE_ROUND),int(final.BATTLE_WINNER),flush=True)
                        os._exit(42)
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
              render_each_step=False,boot_timeout=90,vcmi_timeout=60,user_timeout=120,
              allow_invalid_actions=False,allow_retreat=False,random_heroes=0,random_armies=False,
              random_obstacles=0,random_terrain_chance=0,town_chance=0,warmachine_chance=0,
              creature_bank_chance=0,vcmi_stats_mode="disabled",mana_min=0,mana_max=0,
              random_primary_skills=0,tight_formation_chance=0,mirror_armies=False)
    main_env=VcmiEnv(**args)
    # Strong references in the parent and in each parked worker until os._exit.
    other_env=VcmiEnv(opponent="OTHER_ENV",main_env=main_env,allow_retreat=False,allow_invalid_actions=False,user_timeout=120,vcmi_timeout=60,boot_timeout=90)
    envs=(main_env,other_env)
    workers=[threading.Thread(target=loop,args=(env,side),daemon=True,name=f"castle-side-{side}") for side,env in enumerate(envs)]
    for thread in workers:thread.start()
    require(handoff.done.wait(timeout=300),"both terminal callbacks not received")
    print("CASTLE_BOTH_TERMINALS_PERSISTED",flush=True)
    require(all(t.is_alive() for t in workers),"worker exited before final validation")
    report=validate_records(rows,handoff.ends)
    if reference is not None:require(len(rows)>=a.turn and rows[a.turn-1]["chosen"]==a.action,"branch not reached")
    require({k:model_digest(v) for k,v in paths.items()}==model_sha,"checkpoint changed during fight")
    report["model_sha256"]=model_sha
    print("CASTLE_FINAL_VALIDATION_PASS",flush=True)
    report["terminal_protocol"]="initial_connect_observation_then_first_terminal_ack"
    report["lifetime_protocol"]="retain_both_envs_and_park_workers_until_process_exit"
    report.update(seed=a.seed,policies=list(policies),status="DUAL_CONTROL_COMPLETE",training=False)
    with (out/"result.json").open("xb") as f:
        f.write(encoded(report)+b"\n");f.flush();os.fsync(f.fileno())
    fd=os.open(out,os.O_RDONLY | os.O_DIRECTORY)
    try:os.fsync(fd)
    finally:os.close(fd)
    print("CASTLE_DUAL_RESULT",encoded(report).decode(),flush=True)
    os._exit(0) # native teardown boundary already used in previous pilots

if __name__=="__main__":main()
