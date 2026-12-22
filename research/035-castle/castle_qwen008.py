"""Qwen selects untested legal alternatives; VCMI supplies all labels."""
import json
import time
import urllib.request

URL = 'http://127.0.0.1:8091/v1/chat/completions'
MODEL = 'castle-qwen'


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def menu_for(out, lanes, knowledge):
    from castle_tactics007 import NAMES
    menus = {'A': [], 'B': []}
    for lane in lanes:
        if lane['status'] != 'PASS':
            continue
        seed = lane['seed']
        rows = [json.loads(line) for line in (out/f'seed-{seed}'/f'{seed}-baseline/battle/decisions.jsonl').read_text().splitlines()]
        for r in lane['roots']:
            row = rows[r['turn']-1]
            require(r['complete'] and row['canonical_sha256']==r['root_sha256'] and row['chosen']==r['baseline_action'], 'Qwen root identity')
            base = next(o for o in r['outcomes'] if o['action']==r['baseline_action'])
            best = max(r['outcomes'], key=lambda o:(o['terminal_loss_pct'][1],-o['terminal_loss_pct'][0]))
            options = []
            for j,a in enumerate(row['legal_ids']):
                if a not in r['actions']:
                    options.append(dict(action=a,type=row['action_types'][str(a)],tactics=[round(v,5) for v in row['tactical'][j]],forecast=[round(v,5) for v in row['forecast'][j]]))
            if not options:
                continue
            chosen = []
            for k in range(5):
                pool = [o for o in options if o['type']==k]
                if pool:
                    chosen.append(max(pool,key=lambda o:(o['forecast'][8],-o['forecast'][9],-o['action'])))
            for name in ('near_ally_value','shooter_cover_gain','closing_distance'):
                j=NAMES.index(name)
                o=max(options,key=lambda o:(o['tactics'][j],-o['action']))
                if o not in chosen:
                    chosen.append(o)
            menus[row['policy']].append(dict(seed=seed,turn=r['turn'],side=row['side'],round=row['round'],root_sha256=r['root_sha256'],mode=r['mode'],values=row['values'],slots=row['slots'],tested=r['outcomes'],candidates=chosen,enemy_gain=best['terminal_loss_pct'][1]-base['terminal_loss_pct'][1],own_saving=base['terminal_loss_pct'][0]-best['terminal_loss_pct'][0]))
    for team in menus:
        menus[team]=sorted(menus[team],key=lambda p:(-p['enemy_gain'],-p['own_saving'],p['seed'],p['turn']))[:2]
        i=0
        for p in menus[team]:
            for o in p['candidates']:
                i+=1;o['id']=i
    return dict(knowledge=knowledge,tactical_columns=list(NAMES),teams=menus)


def validate_reply(reply, menu):
    require(type(reply) is dict and set(reply)=={'A','B'}, 'reply teams')
    plans=[]
    for team in ('A','B'):
        v=reply[team];positions=menu['teams'][team]
        if not positions:
            require(v is None,'empty menu');continue
        require(type(v) is dict and set(v)=={'id','reason'} and type(v['id']) is int and isinstance(v['reason'],str) and 0<len(v['reason'])<=1200,'reply schema')
        matches=[(p,o) for p in positions for o in p['candidates'] if o['id']==v['id']]
        require(len(matches)==1,'unknown candidate')
        p,o=matches[0]
        plans.append(dict(team=team,seed=p['seed'],turn=p['turn'],root_sha256=p['root_sha256'],action=o['action'],reason=v['reason']))
    require(len({(p['seed'],p['turn'],p['action']) for p in plans})==len(plans),'duplicate plan')
    return plans


def advise(out, lanes, knowledge):
    menu=menu_for(out,lanes,knowledge)
    result=dict(status='REJECTED',menu=menu,plans=[])
    if not any(menu['teams'].values()):
        result['status']='NO_CANDIDATES';return result
    instruction=('You are a Heroes III Castle tactical mentor. Choose ONE untested menu ID per team, not the engine action ID. '
                 'Action types 0 WAIT,1 DEFEND,2 MOVE,3 MELEE,4 SHOOT. Slots and values use absolute battle sides. '
                 'Forecast indices 8,9 are predicted terminal enemy,own loss fractions. Observed outcomes are own,enemy percentages. '
                 'Primary maximize enemy loss, secondary minimize own loss. Consider support between slow stacks, protect shooters, '
                 'block enemy shooters, cheap retaliation bait, focus fire, waiting and initiative. Tactical features are approximate proxies, '
                 'not proof of reachability or remaining retaliation. No hero spells or resurrection. Do not invent actions. '
                 'Return only JSON {"A":{"id":1,"reason":"testable hypothesis"},"B":{"id":1,"reason":"..."}}; '
                 'null only for an empty team menu. /no_think')
    payload=dict(model=MODEL,messages=[dict(role='system',content=instruction),dict(role='user',content=json.dumps(menu,ensure_ascii=False,allow_nan=False))],temperature=.2,max_tokens=2400,stream=False)
    t=time.monotonic();print('CASTLE_QWEN_BEGIN',flush=True)
    try:
        req=urllib.request.Request(URL,data=json.dumps(payload).encode(),headers={'Content-Type':'application/json'})
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req,timeout=360) as response:
            raw=response.read(2000001)
        require(len(raw)<=2000000,'response too large')
        answer=json.loads(raw);result['response']=answer
        choice=answer['choices'][0];require(choice['finish_reason']=='stop','incomplete Qwen response')
        result.update(status='ACCEPTED',plans=validate_reply(json.loads(choice['message']['content']),menu))
    except (OSError,ValueError,KeyError,IndexError,TypeError) as e:
        result['error']=repr(e)
    result['seconds']=time.monotonic()-t
    print('CASTLE_QWEN_'+result['status'],'seconds',round(result['seconds'],1),'plans',len(result['plans']),flush=True)
    return result
