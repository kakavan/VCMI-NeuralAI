"""Long-thinking Qwen mentor, exact board facts and measured memory."""
import json
from pathlib import Path
import subprocess
import sys
import time
import urllib.request
from castle_qwen010 import menu_for,validate_reply as validate_ids,MODEL,URL
from castle_context011 import load_scene,history,retrieve,prompt,require

MAX_TOKENS=24576


def validate_reply(reply,menu):
    require(type(reply) is dict and set(reply)=={'A','B'},'reply teams')
    simple={}
    for team in ('A','B'):
        v=reply[team]
        if v is None:
            simple[team]=None
            continue
        require(type(v) is dict and set(v)=={'id','actor','target','end_hexes','reason'},'structured answer')
        simple[team]={'id':v['id'],'reason':v['reason']}
    plans=validate_ids(simple,menu)
    for plan in plans:
        team=plan['team'];v=reply[team]
        p=next(p for p in menu['teams'][team] if p['seed']==plan['seed'] and p['turn']==plan['turn'])
        actual=p['scene']['actions'][str(plan['action'])]
        require(type(v['end_hexes']) is list and all(type(i) is int for i in v['end_hexes']),'hex list')
        require(all(v[k]==actual[k] for k in ('actor','target','end_hexes')),'actor/target/destination mismatch')
        plan['facts']=actual
    return plans


def payload_for(menu):
    instruction=('You are a Heroes III Castle tactical research mentor. Reason carefully and take the time needed. '
                 'Choose exactly one UNTESTED candidate MENU id per nonempty team. Actor and target IDs are absolute side:slot; '
                 'copy actor, target and end_hexes exactly from the candidate. Never invent a creature, target or cell. '
                 'Type 0 wait,1 defend,2 move,3 melee,4 shoot. Stack positions are exact hex IDs, action endpoints are engine graph edges. '
                 'can_retaliate is a boolean, not a remaining count. Royal griffins have unlimited retaliation; '
                 'marksmen double shoot, crusaders double strike, zealots no melee penalty, champions charge, archangels fly. '
                 'Resurrection and hero spells unavailable. Predictions are ENEMY then OWN loss in percent; 100 is total loss, '
                 'values outside 0-100 are unreliable network extrapolation, never near zero or certain. Measured outcomes are OWN then ENEMY. '
                 'Maximize enemy terminal loss first, minimize own second. Consider WAIT and positioning, not just immediate attacks. '
                 'Use the measured historical examples to avoid repeating mistakes; they are single-seed comparisons under older policies, not universal rules. '
                 'Treat the recorded best alternative as a control, not a candidate if already tested. '
                 'After reasoning return only JSON: {"A":{"id":1,"actor":"0:6","target":null,"end_hexes":[3],"reason":"short testable hypothesis"},'
                 '"B":{"id":1,"actor":"1:6","target":"0:1","end_hexes":[4],"reason":"short testable hypothesis"}}. '
                 'Null for an empty team. Do not claim a predicted result as fact. /think')
    return dict(model=MODEL,messages=[dict(role='system',content=instruction),dict(role='user',content=json.dumps(prompt(menu),ensure_ascii=False,separators=(',',':'),allow_nan=False))],temperature=.2,max_tokens=MAX_TOKENS,stream=False,chat_template_kwargs={'enable_thinking':True})


def http_request(request_path,response_path):
    payload=Path(request_path).read_bytes()
    req=urllib.request.Request(URL,data=payload,headers={'Content-Type':'application/json'})
    # No wall-clock or socket read timeout. The supervisor can cancel this process.
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req,timeout=None) as response:
        raw=response.read(8000001)
    require(len(raw)<=8000000,'response too large')
    Path(response_path).write_bytes(raw)


def request_until_done(out,payload,stop):
    request=out/'qwen-http-request.json';response=out/'qwen-http-response.json'
    request.write_text(json.dumps(payload,ensure_ascii=False,allow_nan=False))
    if stop.exists():return None
    t=time.monotonic()
    with (out/'qwen-http.log').open('w') as log:
        proc=subprocess.Popen([sys.executable,str(Path(__file__).resolve()),'--http',str(request),str(response)],stdout=log,stderr=log)
        try:
            while True:
                try:
                    rc=proc.wait(timeout=15)
                    require(rc==0,'Qwen HTTP process failed; see qwen-http.log')
                    return json.loads(response.read_bytes())
                except subprocess.TimeoutExpired:
                    if stop.exists():return None
                    print('CASTLE_QWEN_THINKING',round(time.monotonic()-t,1),'seconds',flush=True)
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:proc.wait(timeout=5)
                except subprocess.TimeoutExpired:proc.kill();proc.wait()


def advise(out,lanes,knowledge,state):
    menu=menu_for(out,lanes,knowledge)
    result=dict(status='REJECTED',menu=menu,plans=[])
    if not any(menu['teams'].values()):
        result['status']='NO_CANDIDATES';return result
    t=time.monotonic();print('CASTLE_QWEN_BEGIN',flush=True)
    try:
        records=history(state)
        result['memory_records']=len(records)
        names=[x['upgrade'] for x in knowledge['levels']]
        for ps in menu['teams'].values():
            for p in ps:
                p['scene']=load_scene(out,p,names)
                p['memory']=retrieve(records,p['root_sha256'],p['turn'])
        payload=payload_for(menu);result['request']=payload
        result['request_bytes']=len(json.dumps(payload,ensure_ascii=False).encode())
        answer=request_until_done(out,payload,state/'STOP')
        if answer is None:
            result['status']='STOP_REQUESTED'
        else:
            result['response']=answer
            choice=answer['choices'][0];result['usage']=answer.get('usage',{})
            result['finish_reason']=choice['finish_reason']
            require(choice['finish_reason']=='stop','incomplete Qwen response')
            result.update(status='ACCEPTED',plans=validate_reply(json.loads(choice['message']['content']),menu))
    except (OSError,ValueError,KeyError,IndexError,TypeError,subprocess.SubprocessError) as e:
        result['error']=repr(e)
        print('CASTLE_QWEN_REJECT_REASON',repr(e),flush=True)
    result['seconds']=time.monotonic()-t
    print('CASTLE_QWEN_'+result['status'],'seconds',round(result['seconds'],1),'plans',len(result['plans']),flush=True)
    return result


if __name__=='__main__':
    require(len(sys.argv)==4 and sys.argv[1]=='--http','HTTP worker args')
    http_request(sys.argv[2],sys.argv[3])
