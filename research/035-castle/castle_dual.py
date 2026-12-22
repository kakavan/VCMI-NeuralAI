#!/usr/bin/env python3
"""One native battle, two connected user environments, one ordered decision journal."""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import threading
import traceback
import numpy as np
from vcmi_gym.envs.v15.vcmi_env import VcmiEnv
from tactical_policy028 import choose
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
    p.add_argument("--left",choices=POLICIES,required=True)
    p.add_argument("--right",choices=POLICIES,required=True)
    a=p.parse_args()
    out=a.out;out.mkdir(exist_ok=False)
    rows=[];ends={};lock=threading.Lock()
    policies=(a.left,a.right)
    def values(env,obs):
        nodes=env.Player.decode_many(obs["nodes"]["Player"])
        return [int(x.ARMY_VALUE_NOW_REL0) for x in sorted(nodes,key=lambda x:x.BATTLE_SIDE)]
    def loop(env,side):
        try:
            env.connect() # connects and resets once; do not call reset again
            require(env.side==side,"wrong environment side")
            obs=env.obs
            for n in range(1,501):
                ids=[int(x) for x in obs["active_action_ids"]]
                require(ids and len(ids)==len(set(ids)),"legal ids")
                require(all(0<=i<len(obs["nodes"]["Action"]) for i in ids),"action range")
                players=env.Player.decode_many(obs["nodes"]["Player"])
                require([int(x.BATTLE_SIDE) for x in players if x.IS_ACTIVE]==[side],"wrong active player")
                kind={i:int(v.ACTION_TYPE) for i,v in zip(ids,env.Action.decode_many(obs["nodes"]["Action"][ids]))}
                require(set(kind.values())<=set(range(5)),"unexpected action type")
                g=env.Global.decode_one(obs["nodes"]["Global"][0])
                text=env.render()
                payload=encoded(obs)
                action=choose(obs,ids,kind,policies[side],a.seed,n)
                row={"side":side,"local_step":n,"round":int(g.BATTLE_ROUND),"policy":policies[side],
                     "legal_ids":ids,"action_types":{str(k):v for k,v in kind.items()},"chosen":int(action),
                     "values":values(env,obs),"slots":{k:cells(text,k) for k in ROWS},
                     "graph_sha256":hashlib.sha256(payload).hexdigest()}
                with lock:
                    row["turn"]=len(rows)+1
                    if not rows:validate_initial(row)
                    require(action in ids,"chosen action illegal")
                    graphfile=out/f"graph-{row['turn']:04d}.json.gz"
                    with gzip.open(graphfile,"wb") as f:f.write(payload)
                    with (out/"decisions.jsonl").open("a") as f:
                        f.write(encoded(row).decode()+"\n");f.flush();os.fsync(f.fileno())
                    rows.append(row)
                    if len(rows)==1 or len(rows)%20==0:print("CASTLE_TURN",len(rows),"side",side,"round",row["round"],flush=True)
                obs,r,term,trunc,info=env.step(action)
                if term or trunc:
                    final=env.Global.decode_one(obs["nodes"]["Global"][0])
                    end={"side":side,"steps":n,"terminal":bool(term),"truncated":bool(trunc),
                         "winner":int(final.BATTLE_WINNER),"values":values(env,obs)}
                    with lock:
                        ends[side]=end
                        (out/f"terminal-{side}.json").write_bytes(encoded(end)+b"\n")
                        with gzip.open(out/f"terminal-{side}-graph.json.gz","wb") as f:f.write(encoded(obs))
                    return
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
    def second():
        try:loop(VcmiEnv(opponent="OTHER_ENV",main_env=main_env,allow_retreat=False,allow_invalid_actions=False,user_timeout=120,vcmi_timeout=60,boot_timeout=90),1)
        except BaseException:
            traceback.print_exc();os._exit(1)
    thread=threading.Thread(target=second,daemon=True);thread.start()
    loop(main_env,0)
    thread.join(timeout=120)
    require(not thread.is_alive(),"second side did not finish")
    report=validate_records(rows,ends)
    report.update(seed=a.seed,policies=list(policies),status="DUAL_CONTROL_COMPLETE",training=False)
    (out/"result.json").write_bytes(encoded(report)+b"\n")
    print("CASTLE_DUAL_RESULT",encoded(report).decode(),flush=True)
    os._exit(0) # native teardown boundary already used in previous pilots

if __name__=="__main__":main()
