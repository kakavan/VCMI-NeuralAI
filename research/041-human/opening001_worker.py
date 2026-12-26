#!/usr/bin/env python3
"""OPENING001: exact recorded Gym prefix, one forced root action, frozen B on both sides."""
import hashlib,json,os,sys
from pathlib import Path
import numpy as np

def need(ok,msg):
    if not ok:raise ValueError(msg)
def check_reseed_env(plan,env):
    seed=plan['reseed'];turn=plan['turn']
    need(type(turn) is int and turn>=1,'invalid root turn')
    if seed is None:
        need('CASTLE_RESEED' not in env and 'CASTLE_RESEED_TURN' not in env,'unseeded env must be empty')
    else:
        need(type(seed) is int and 0<seed<2147483647,'invalid seed')
        need(env.get('CASTLE_RESEED')==str(seed) and env.get('CASTLE_RESEED_TURN')==str(turn),'053 reseed env identity')
def transform(path):
    raw=Path(path).read_bytes()
    need(hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()=='e4d437df6ff97a74baf931d24ad24140391a34f7','exam_dual source pin')
    s=raw.decode()
    def once(old,new):
        nonlocal s
        need(s.count(old)==1,'source anchor '+old)
        s=s.replace(old,new,1)
    once('    out=a.out;out.mkdir(exist_ok=False)', '''    out=a.out;out.mkdir(exist_ok=False)
    os.environ.pop("CASTLE_RESEED_REQUEST",None)
    if OPENING["reseed"] is not None:
        os.environ["CASTLE_RESEED_REQUEST"]=str(out.resolve()/"native-reseed-request.txt")''')
    once('                    if side in model:action=greedy(row,rows,scores,tactical)',
         '                    if side in model:action=opening_choose(row,rows,scores,tactical,graph,text,out)')
    once('                obs=env.filter_obs(env.connector.step(action))','''                if OPENING["reseed"] is not None and row["turn"]==OPENING["turn"]:
                    request=out.resolve()/"native-reseed-request.txt"
                    tmp=request.with_suffix(".tmp")
                    with tmp.open("x") as f:
                        f.write(f"{OPENING['reseed']} {OPENING['turn']} {side}\\n")
                        f.flush();os.fsync(f.fileno())
                    require(not request.exists() and not request.with_suffix(".txt.consumed").exists(),"duplicate reseed")
                    os.replace(tmp,request)
                obs=env.filter_obs(env.connector.step(action))''')
    return compile(s,str(path),'exec')

def choose_policy(row,previous,z,tactical,policy):
    from greedy import greedy
    if policy=='greedy005':return greedy(row,previous,z,tactical)
    need(policy=='greedy025','policy')
    # Preserve the progress guard exactly. Only the normal tie margin differs.
    if row['round']>=18 or (len(previous)>=8 and all(r['values']==row['values'] for r in previous[-8:])):
        return greedy(row,previous,z,tactical)
    ids=row['legal_ids'];best=float(z[:,8].max())
    return ids[min((i for i in range(len(ids)) if best-float(z[i,8])<=.025),key=lambda i:(float(z[i,9]),ids[i]))]

def opening_choose(row,previous,z,tactical,graph,text,out):
    import common as C
    from castle_context011 import scene,board_rows
    from import_human041 import NAMES
    plan=OPENING;turn=row['turn']
    if turn<=plan['turn']:
        expected=plan['prefix'][turn-1]
        for k in ('turn','side','round','values','canonical_sha256','legal_ids','action_types'):
            need(row[k]==expected[k],f'prefix/root mismatch {turn} {k}')
        if turn<plan['turn']:return int(expected['chosen'])
        need(expected['chosen']==plan['baseline'] and row['side']==plan['side'],'root baseline/side')
        need(choose_policy(row,previous,z,tactical,'greedy005')==plan['baseline'],'frozen B baseline choice differs')
        ids=row['legal_ids']
        facts=scene(graph,row,board_rows(text),NAMES,set(ids))
        context,features=C.features(graph,row,z,ids)
        root=dict(canonical_sha256=row['canonical_sha256'],turn=turn,side=row['side'],round=row['round'],
            actor=facts['actor'],stacks=facts['stacks'],context=context,legal_ids=ids,actions=facts['actions'],
            features=features,forecast=z.tolist(),tactical=np.asarray(tactical).tolist(),
            graph=graph,values=row['values'])
        with (out/'opening-root.json').open('x') as f:json.dump(root,f,allow_nan=False)
        (out/'opening-render.txt').write_text(text)
        aid=plan['action'];need(aid in ids,'root action illegal')
        print('OPENING_ROOT_MATCH',plan['id'],turn,aid,facts['actor'],flush=True)
        return int(aid)
    return int(choose_policy(row,previous,z,tactical,plan['policy']))

def main():
    global OPENING
    source=Path(os.environ['OPENING_SOURCE']).resolve()
    sys.path.insert(0,str(source.parent))
    sys.path.insert(0,str(source.parent.parent/'050-qwen-rules'))
    import common
    OPENING=json.loads(Path(os.environ['OPENING_PLAN']).read_text())
    check_reseed_env(OPENING,os.environ)
    need(OPENING['policy'] in ('greedy005','greedy025'),'continuation policy')
    need(len(OPENING['prefix'])==OPENING['turn'],'prefix count')
    exec(transform(source),{'__name__':'__main__','__file__':str(source),'OPENING':OPENING,'opening_choose':opening_choose})
if __name__=='__main__':main()
