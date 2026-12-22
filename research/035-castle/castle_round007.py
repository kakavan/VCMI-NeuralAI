"""Persist and independently verify explicit native round-limit exclusions."""
import hashlib
import json
import os
from pathlib import Path

class RoundLimit(RuntimeError):
    pass

def require(ok,msg):
    if not ok: raise ValueError(msg)

def write_limit(out,raw,round_no,winner,side,seed,hashes,decisions,limit):
    require(round_no>=limit and side in (0,1) and decisions>0,'limit evidence')
    meta={'schema':1,'category':'native_round_limit','round':round_no,'max_rounds':int(limit),'winner':winner,
          'side':side,'seed':seed,'model_sha256':hashes,'decisions':decisions,'graph_sha256':hashlib.sha256(raw).hexdigest()}
    for path,content in ((out/'round-limit-graph.json',raw),(out/'round-limit.json',json.dumps(meta,sort_keys=True).encode()+b'\n')):
        with path.open('xb') as f:f.write(content);f.flush();os.fsync(f.fileno())
    fd=os.open(out,os.O_RDONLY|os.O_DIRECTORY)
    try:os.fsync(fd)
    finally:os.close(fd)

def verify_limit(case,row,hashes):
    import numpy as np
    from vcmi_gym.envs.v15.vcmi_env import Global
    from vcmi_gym.envs.v15.pyconnector import MAX_ROUNDS
    require(row['returncode']==42 and not any(row[k] for k in ('timeout','leftover_group','forced_cleanup','group_present_after_cleanup')),'round-limit lifecycle')
    p=case/'battle';m=json.loads((p/'round-limit.json').read_text());raw=(p/'round-limit-graph.json').read_bytes()
    require(m['schema']==1 and m['category']=='native_round_limit' and m['seed']==row['seed'] and m['model_sha256']==hashes and m['side'] in (0,1),'round-limit identity')
    require(hashlib.sha256(raw).hexdigest()==m['graph_sha256'],'round-limit graph hash')
    g=json.loads(raw);v=Global.decode_one(np.asarray(g['nodes']['Global'][0],dtype=np.float32))
    require(m['max_rounds']==MAX_ROUNDS and m['round']==int(v.BATTLE_ROUND)>=MAX_ROUNDS and m['winner']==int(v.BATTLE_WINNER),'round-limit decoded observation')
    rows=[json.loads(line) for line in (p/'decisions.jsonl').read_text().splitlines()]
    require(len(rows)==m['decisions'] and [r['turn'] for r in rows]==list(range(1,len(rows)+1)) and rows[-1]['round']<=m['round'],'round-limit journal')
    require(all(r['policy']==(row['left'],row['right'])[r['side']] and r['model_sha256']==hashes[r['policy']] for r in rows),'round-limit team identity')
    return m

def accepted_seeds(lanes,expected):
    require(len(lanes)==len(expected) and {r['seed'] for r in lanes}==set(expected),'lane coverage')
    require(all(r['status'] in ('PASS','ROUND_LIMIT') for r in lanes),'unknown lane failure')
    good={r['seed'] for r in lanes if r['status']=='PASS'}
    require(len(good)>=4 and sum((s-min(expected))%2==0 for s in good)>=2 and sum((s-min(expected))%2==1 for s in good)>=2,'insufficient balanced completed lanes')
    return good
