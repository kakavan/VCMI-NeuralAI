"""Compact Qwen tactical request; preserve menu IDs and measured outcomes."""
import json

MAX_TOKENS = 1024
TIMEOUT = 600


def compact(menu):
    fields = ('Qty','HP left','HP','Speed','Attack','Defense','Dmg (min)','Dmg (max)','Shots','Queue','State')
    result = {'slots_order':[x['upgrade'] for x in menu['knowledge']['levels']],
              'stack_columns':list(fields),'tactical_columns':menu['tactical_columns'],
              'tested_columns':['action_type','own_enemy_terminal_pct','own_enemy_after_1_3_5'],
              'candidate_columns':['menu_id','action_type','tactical_vector','pred_enemy_own_terminal_fraction'],
              'teams':{}}
    for team, positions in menu['teams'].items():
        result['teams'][team] = []
        for p in positions:
            stacks = [[[p['slots'][k][s][i] for k in fields] for i in range(7)] for s in (0,1)]
            tested = [[o['action_type'],o['terminal_loss_pct'],[o['interval_loss_pct'][str(h)] for h in (1,3,5)]] for o in p['tested']]
            candidates = [[o['id'],o['type'],[round(v,3) for v in o['tactics']],[round(v,3) for v in o['forecast'][8:10]]] for o in p['candidates']]
            result['teams'][team].append(dict(side=p['side'],round=p['round'],values=p['values'],stacks=stacks,tested=tested,candidates=candidates))
    return result


def payload_for(menu, model):
    instruction = ('Heroes III Castle tactical experiment. Choose one untested menu ID per team, null only if its menu is empty. '
                   'Types 0 wait,1 defend,2 move,3 melee,4 shoot. Stack arrays and values use absolute sides; side is the actor side. '
                   'Measured losses are own/enemy percentages; predicted terminal losses are enemy/own fractions. '
                   'Maximize enemy terminal loss first, minimize own second. Castle: marksmen double shoot, royal griffins unlimited retaliation, '
                   'crusaders double strike, zealots no melee penalty, champions charge bonus, archangels fly; resurrection and hero spells unavailable. '
                   'Use mutual support, shooter screens, cheap retaliation bait where applicable, focus fire and WAIT tempo. Geometry/order features are proxies. '
                   'Return only compact JSON {"A":{"id":1,"reason":"one short tactical hypothesis"},"B":{"id":1,"reason":"one short tactical hypothesis"}}. '
                   'No extended analysis. /no_think')
    return dict(model=model,messages=[dict(role='system',content=instruction),dict(role='user',content=json.dumps(compact(menu),ensure_ascii=False,separators=(',',':'),allow_nan=False))],temperature=.1,max_tokens=MAX_TOKENS,stream=False,chat_template_kwargs={'enable_thinking':False})
