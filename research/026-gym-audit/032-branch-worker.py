#!/usr/bin/env python3
"""028D: full root-action evaluation at newly generated positions."""
import argparse
from night_quarantine029 import EXIT_MISMATCH
import gzip
from canonical031 import Frames
from night032 import capture
from tactical_policy028 import choose, POLICIES
import os
import sys
import traceback
import hashlib
import json
import random
import time
from pathlib import Path
import numpy as np
from vcmi_gym.envs.v15.vcmi_env import VcmiEnv
from vcmi_gym.envs.v15.pyconnector import ACTION_TYPES

def clean(x):
    if isinstance(x, np.ndarray):
        return clean(x.tolist())
    if isinstance(x, np.generic):
        return x.item()
    if hasattr(x, "_asdict"):
        return clean(x._asdict())
    if isinstance(x, dict):
        return {str(k): clean(v) for k,v in x.items()}
    if isinstance(x, (tuple,list)):
        return [clean(v) for v in x]
    return x

def encoded(x):
    return json.dumps(clean(x), sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",",":")).encode()

def snapshot(obs):
    return hashlib.sha256(encoded(obs)).hexdigest()

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--seed",type=int,default=271828)
    p.add_argument("--max-steps",type=int,default=500)
    p.add_argument("--map",required=True)
    p.add_argument("--opponent",choices=("StupidAI","BattleAI"),required=True)
    p.add_argument("--policy",choices=("legacy",)+POLICIES,required=True)
    p.add_argument("--army-target",type=int,choices=(0,30000,100000),required=True)
    p.add_argument("--reference",type=Path,required=True)
    p.add_argument("--branch-step",type=int,required=True)
    p.add_argument("--force-action",type=int,required=True)
    p.add_argument("--continuation-seed",type=int,required=True)
    p.add_argument("--continuation-policy",choices=("attack_first","retaliation_aware"),required=True)
    p.add_argument("--control",action="store_true")
    a=p.parse_args()
    reference=[json.loads(line) for line in a.reference.read_text().splitlines()]
    pos=2+2*(a.branch_step-1)
    assert a.policy=="attack_first" and a.opponent=="StupidAI" and a.army_target==0
    assert a.force_action in reference[pos]["legal_ids"]
    assert (a.control and a.continuation_policy=="attack_first" and a.continuation_seed==a.seed and a.force_action==reference[pos]["chosen"]) or (not a.control and a.continuation_seed in range(88201,88203))
    assert a.map=="gym/ml-mini.vmap"
    assert a.policy=="attack_first" and a.army_target==0
    assert a.max_steps==500
    out=a.out.resolve()
    out.mkdir(parents=True,exist_ok=False)
    rng=random.Random(a.seed)
    start=time.monotonic()
    env=None
    with (out/"trace.jsonl").open("x",encoding="utf-8",buffering=1) as f:
        def record(**row):
            f.write(encoded(row).decode()+"\n")
        army_config=dict(random_armies=True,random_army_value_min=a.army_target,random_army_value_max=a.army_target,random_army_target_var=20) if a.army_target else dict(random_armies=False)
        record(event="start",seed=a.seed,map=a.map,opponent=a.opponent,role="attacker",policy="uniform_active_action" if a.policy=="legacy" else a.policy,max_steps=a.max_steps,**({"army_config":army_config} if a.army_target else {}))
        print("BOOT",flush=True)
        try:
            env=VcmiEnv(mapname=a.map,seed=a.seed,role="attacker",
                        opponent=a.opponent,render_each_step=False,
                        boot_timeout=90,vcmi_timeout=30,user_timeout=90,
                        allow_invalid_actions=False,allow_retreat=False,
                        random_heroes=0,random_obstacles=0,
                        random_terrain_chance=0,town_chance=0,warmachine_chance=0,
                        vcmi_stats_mode="disabled",mana_min=0,mana_max=0,
                        random_primary_skills=0,tight_formation_chance=0,mirror_armies=False,**army_config)
            # Constructor already reset the environment; no second reset here.
            obs=env.obs
            frames=Frames(out)
            payload=frames.capture(encoded(obs))
            initial=hashlib.sha256(payload).hexdigest()
            state_hash=initial
            record(event="initial",sha256=initial,players=env.pnodes_start,
                   shapes={k:list(v.shape) for k,v in obs["nodes"].items()})
            print("INITIAL_STATE",initial,flush=True)
            def quarantine(diagnostic):
                # No successful result is emitted. Close raw partial evidence
                # and publish an explicit diagnostic before distinct exit.
                frames.close()
                f.flush()
                os.fsync(f.fileno())
                with (out/"observations.jsonl.gz").open("rb") as bf:
                    os.fsync(bf.fileno())
                tmp=out/"prefix-mismatch.tmp"
                with tmp.open("xb") as df:
                    df.write(encoded(diagnostic)+b"\n")
                    df.flush()
                    os.fsync(df.fileno())
                os.replace(tmp,out/"prefix-mismatch.json")
                fd=os.open(out,os.O_RDONLY | os.O_DIRECTORY)
                try:os.fsync(fd)
                finally:os.close(fd)
                print("REPLAY_MISMATCH",encoded(diagnostic).decode(),flush=True)
                os._exit(EXIT_MISMATCH)
            reward=0.0
            term=trunc=False
            info={}
            for n in range(1,a.max_steps+1):
                ids=[int(x) for x in obs["active_action_ids"]]
                if not ids or len(ids)!=len(set(ids)):
                    raise RuntimeError("empty or duplicated legal action IDs")
                actions=obs["nodes"]["Action"]
                if any(i<0 or i>=len(actions) for i in ids):
                    raise RuntimeError("invalid action index")
                kind={i:int(v.ACTION_TYPE) for i,v in zip(ids,env.Action.decode_many(actions[ids]))}
                if not set(kind.values())<=set(ACTION_TYPES.values()):
                    raise RuntimeError("unknown active action type")
                # A different initial graph must never be treated as the same
                # battle. Save both hashes and legal IDs before any action.
                if n==1 and state_hash!=reference[1]["sha256"]:
                    quarantine({"schema":2,"category":"initial_state_mismatch","step":1,"branch_step":a.branch_step,
                                "expected":{"sha256":reference[1]["sha256"],"legal_ids":reference[2]["legal_ids"]},
                                "actual":{"sha256":state_hash,"legal_ids":ids}})
                action=rng.choice(sorted(ids)) if a.policy=="legacy" else choose(obs,ids,kind,a.policy,a.seed,n)
                if n<=a.branch_step:
                    expected=reference[2+2*(n-1)]
                    assert state_hash==expected["sha256"] and ids==expected["legal_ids"] and kind=={int(k):v for k,v in expected["action_types"].items()}, "prefix state/legality mismatch"
                    assert action==expected["chosen"], "prefix policy mismatch"
                    if n==a.branch_step:
                        action=a.force_action
                else:
                    action=choose(obs,ids,kind,a.continuation_policy,a.continuation_seed,n)
                capture(out,env,n,state_hash)
                record(event="decision",step=n,sha256=state_hash,legal_ids=ids,action_types=kind,chosen=action)
                obs,r,term,trunc,info=env.step(action)
                payload=frames.capture(encoded(obs))
                state_hash=hashlib.sha256(payload).hexdigest()
                if n<a.branch_step:
                    expected=reference[3+2*(n-1)]
                    if not (state_hash==expected["sha256"] and float(r)==expected["reward"] and not term and not trunc):
                        diagnostic={"schema":1,"category":"prefix_transition_mismatch","step":n,"branch_step":a.branch_step,
                                    "expected":{k:expected[k] for k in ("sha256","reward","terminated","truncated")},
                                    "actual":{"sha256":state_hash,"reward":float(r),"terminated":bool(term),"truncated":bool(trunc)}}
                        quarantine(diagnostic)
                reward+=float(r)
                record(event="transition",step=n,sha256=state_hash,reward=r,terminated=bool(term),truncated=bool(trunc),info=info)
                if n==1 or n%20==0 or term or trunc:
                    print("STEP",n,"round",info.get("round"),"legal",len(ids),"reward",round(reward,3),flush=True)
                if term or trunc:
                    break
            assert n>=a.branch_step,"branch not reached"
            status="terminal" if term and not trunc else "engine_truncated" if trunc else "external_step_limit"
            result=dict(status=status,seed=a.seed,steps=n,initial_sha256=initial,final_sha256=state_hash,
                        reward=reward,info=info,players_final=env.Player.decode_many(obs["nodes"]["Player"]),
                        wall_seconds=time.monotonic()-start)
            if not a.control:
                result.update(branch_step=a.branch_step,forced_action=a.force_action,continuation_seed=a.continuation_seed,continuation_policy=a.continuation_policy)
            frames.close()
            with (out/"observations.jsonl.gz").open("rb") as frame_file:
                os.fsync(frame_file.fileno())
            result["exit_strategy"]="process_boundary"
            record(event="result",**result)
            f.flush()
            os.fsync(f.fileno())
            f.close()
            tmp=out/"result.tmp"
            with tmp.open("xb") as rf:
                rf.write(encoded(result)+b"\n")
                rf.flush()
                os.fsync(rf.fileno())
            os.replace(tmp,out/"result.json")
            fd=os.open(out,os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
            print("BATTLE_RESULT",encoded(result).decode(),flush=True)
            print("PROCESS_BOUNDARY_EXIT: native teardown deliberately skipped",flush=True)
            sys.stdout.flush()
            sys.stderr.flush()
            os._exit(0)
        except BaseException:
            traceback.print_exc()
            sys.stderr.flush()
            os._exit(1)
if __name__=="__main__":
    main()
