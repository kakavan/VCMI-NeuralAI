#!/usr/bin/env python3
"""027B: verified prefix plus explicit continuation policies."""
import argparse
import os
import sys
import traceback
import hashlib
import json
import random
import time
from pathlib import Path
from rollout_policy027 import choose, POLICIES, SEEDS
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
    p.add_argument("--reference",type=Path,required=True)
    p.add_argument("--force-action",type=int,required=True)
    p.add_argument("--policy",choices=("legacy",)+POLICIES,required=True)
    p.add_argument("--policy-seed",type=int,required=True)
    a=p.parse_args()
    assert (a.policy=="legacy" and a.policy_seed==0) or (a.policy in POLICIES and a.policy_seed in SEEDS)
    reference=[json.loads(line) for line in a.reference.read_text().splitlines()]
    branch_step=11
    assert a.seed==271837 and a.max_steps==500
    ref_decision=reference[2+2*(branch_step-1)]
    assert ref_decision["step"]==branch_step and a.force_action in ref_decision["legal_ids"]
    out=a.out.resolve()
    out.mkdir(parents=True,exist_ok=False)
    rng=random.Random(a.seed)
    start=time.monotonic()
    env=None
    with (out/"trace.jsonl").open("x",encoding="utf-8",buffering=1) as f:
        def record(**row):
            f.write(encoded(row).decode()+"\n")
        record(event="start",seed=a.seed,map="gym/ml-mini.vmap",opponent="StupidAI",role="attacker",policy="uniform_active_action",max_steps=a.max_steps)
        print("BOOT",flush=True)
        try:
            env=VcmiEnv(mapname="gym/ml-mini.vmap",seed=a.seed,role="attacker",
                        opponent="StupidAI",render_each_step=False,
                        boot_timeout=90,vcmi_timeout=30,user_timeout=90,
                        allow_invalid_actions=False,allow_retreat=False,
                        random_armies=False,random_heroes=0,random_obstacles=0,
                        random_terrain_chance=0,town_chance=0,warmachine_chance=0,
                        vcmi_stats_mode="disabled")
            # Constructor already reset the environment; no second reset here.
            obs=env.obs
            initial=snapshot(obs)
            assert initial==reference[1]["sha256"], "initial state differs"
            record(event="initial",sha256=initial,players=env.pnodes_start,
                   shapes={k:list(v.shape) for k,v in obs["nodes"].items()})
            print("INITIAL_STATE",initial,flush=True)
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
                action=rng.choice(sorted(ids))
                if n<=branch_step:
                    expected=reference[2+2*(n-1)]
                    assert snapshot(obs)==expected["sha256"], "prefix state mismatch"
                    assert ids==expected["legal_ids"], "prefix legal list mismatch"
                    assert kind=={int(k):v for k,v in expected["action_types"].items()}, "prefix type mismatch"
                    assert action==expected["chosen"], "prefix policy mismatch"
                    if n==branch_step:
                        # Save the actual full exported observation, not an engine snapshot.
                        (out/"branch-observation.json").write_bytes(encoded(obs))
                        (out/"branch-meta.json").write_bytes(encoded(dict(step=n,action=a.force_action,players=env.Player.decode_many(obs["nodes"]["Player"]),action_descriptions={i:v for i,v in zip(ids,env.Action.decode_many(actions[ids]))}))+b"\n")
                        action=a.force_action
                if n>branch_step and a.policy!="legacy":
                    action=choose(ids,kind,a.policy,a.policy_seed,n)
                record(event="decision",step=n,sha256=snapshot(obs),legal_ids=ids,action_types=kind,chosen=action)
                obs,r,term,trunc,info=env.step(action)
                if n<branch_step:
                    expected=reference[3+2*(n-1)]
                    assert snapshot(obs)==expected["sha256"] and float(r)==expected["reward"], "prefix transition mismatch"
                    assert not term and not trunc, "prefix ended early"
                reward+=float(r)
                record(event="transition",step=n,sha256=snapshot(obs),reward=r,terminated=bool(term),truncated=bool(trunc),info=info)
                if n==1 or n%20==0 or term or trunc:
                    print("STEP",n,"round",info.get("round"),"legal",len(ids),"reward",round(reward,3),flush=True)
                if term or trunc:
                    break
            assert n>=branch_step, "branch not reached"
            status="terminal" if term and not trunc else "engine_truncated" if trunc else "external_step_limit"
            result=dict(status=status,seed=a.seed,steps=n,initial_sha256=initial,final_sha256=snapshot(obs),
                        reward=reward,info=info,players_final=env.Player.decode_many(obs["nodes"]["Player"]),
                        wall_seconds=time.monotonic()-start)
            if a.policy!="legacy":
                result.update(continuation_policy=a.policy,continuation_seed=a.policy_seed)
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
