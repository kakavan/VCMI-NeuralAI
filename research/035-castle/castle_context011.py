"""Join pinned renderer aliases to V15 occupancy; verified measured mentor memory."""
import gzip
import hashlib
import json
import math
import re
from collections import Counter, defaultdict

CELL = re.compile(r'\x1b\[(0|31|34|90)m(\x1b\[107m\x1b\[7m)?([0-6A-Z⨻✶△○◌◼▏▕])(?:[↠↞])?\x1b\[0m')
FIELDS = ('Qty','HP left','HP','Speed','Attack','Defense','Dmg (min)','Dmg (max)','Shots','Queue','State')


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def board_rows(text):
    return [s.split('┨',1)[1].split('┠',1)[0] for s in text.splitlines() if '┨' in s and '┠' in s]


def decode_board(rows):
    require(len(rows)==11,'renderer board rows')
    occupancy={};active=set()
    for y,row in enumerate(rows):
        cells=[m.groups() for m in CELL.finditer(row) if m.group(3) not in ('▏','▕')]
        require(len(cells)==15,'renderer board columns')
        for x,(color,highlight,symbol) in enumerate(cells):
            if symbol in '0123456':
                require(color in ('31','34'),'renderer stack color')
                key=(int(color=='34'),int(symbol));occupancy[15*y+x]=key
                if highlight:active.add(key)
            else:
                require(symbol not in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ','unexpected special stack')
    require(len(active)==1,'renderer active alias')
    return occupancy, next(iter(active))


def edges(g,key):
    e=g['edges'].get(str(key),{'index':[[],[]],'attrs':[]})
    a,b=e['index'];v=e['attrs'];require(len(a)==len(b)==len(v),'edge shape')
    return zip(a,b,v)


def scene(g,row,rows,names,actions):
    occ,active=decode_board(rows);units=g['nodes']['Unit'];side=row['side']
    require(side in (0,1) and len(names)==7 and g['active_action_ids']==row['legal_ids'],'scene identity')
    positions=defaultdict(set)
    for u,h,_ in edges(g,('Unit','Occupies','Hex')):
        require(0<=u<len(units) and 0<=h<165,'occupancy index');positions[u].add(h)
    mapping={};seen=set();stacks=[];actor=[]
    for i,u in enumerate(units):
        require(len(u)==35 and u[4] in (0,1) and positions[i],'unit attributes')
        require(all(h in occ for h in positions[i]),'renderer occupancy missing')
        keys={occ[h] for h in positions[i]};require(len(keys)==1,'unit crosses aliases')
        s,slot=next(iter(keys));require(s==(side if u[4]==0 else 1-side),'unit side mismatch')
        require((s,slot) not in mapping.values() and not (seen&positions[i]),'duplicate unit alias/cell')
        require({h for h,k in occ.items() if k==(s,slot)}==positions[i],'renderer extra cells')
        mapping[i]=(s,slot);seen.update(positions[i]);stats={k:row['slots'][k][s][slot] for k in FIELDS}
        require(type(stats['Qty']) is int and stats['Qty']>0,'alive slot mismatch')
        label=f'{s}:{slot}';stacks.append(dict(id=label,creature=names[slot],hexes=sorted(positions[i]),stats=[stats[k] for k in FIELDS],can_retaliate='R' in stats['State'],unlimited_retaliation=names[slot]=='royalGriffin'))
        if u[3]==1:actor.append(i)
    expected={(s,i) for s in (0,1) for i in range(7) if type(row['slots']['Qty'][s][i]) is int and row['slots']['Qty'][s][i]>0}
    require(seen==set(occ) and set(mapping.values())==expected and len(actor)==1 and mapping[actor[0]]==active and active[0]==side,'active/slot coverage')
    aid=actor[0];label=lambda i:f'{mapping[i][0]}:{mapping[i][1]}'
    ends=defaultdict(set);targets=defaultdict(set)
    for a,h,_ in edges(g,('Action','EndsAt','Hex')):
        if a in actions:require(0<=h<165,'end hex');ends[a].add(h)
    for name in ('IsMeleedBy','IsShotBy'):
        for u,a,v in edges(g,('Unit',name,'Action')):
            if a in actions and list(v)==[0.,1.]:targets[a].add(u)
    out={}
    for a in actions:
        k=row['action_types'][str(a)];target=targets[a]
        require(a in row['legal_ids'] and (len(target)==1 if k in (3,4) else not target),'action target identity')
        require(all(i in mapping and mapping[i][0]!=side for i in target),'target side')
        out[str(a)]=dict(type=k,actor=label(aid),target=label(next(iter(target))) if target else None,end_hexes=sorted(ends[a]))
    return dict(actor=label(aid),stack_columns=list(FIELDS),stacks=stacks,actions=out,hex_convention='index=15*y+x, zero based, 11 rows by 15 columns; end_hexes are engine action edges, not full path')


def load_scene(out,p,names):
    from canonical031 import normalize
    battle=out/f"seed-{p['seed']}"/f"{p['seed']}-baseline/battle"
    row=json.loads((battle/'decisions.jsonl').read_text().splitlines()[p['turn']-1])
    with gzip.open(battle/f"graph-{p['turn']:04d}.json.gz",'rb') as f:raw=f.read()
    require(hashlib.sha256(raw).hexdigest()==row['graph_sha256'] and hashlib.sha256(normalize(raw)).hexdigest()==p['root_sha256']==row['canonical_sha256'],'scene graph hash')
    actions={o['action'] for o in p['candidates']}|{o['action'] for o in p['tested']}
    return scene(json.loads(normalize(raw)),row,json.loads((battle/f"board-{p['turn']:04d}.json").read_text()),names,actions)


def history(state):
    from castle_publish009 import make_report
    result=[];seen=set()
    for p in sorted(state.glob('*/summary.json')):
        summary=json.loads(p.read_text())
        for entry in summary['batches']:
            if entry['status']!='TRAINED':continue
            seed=entry['first_seed'];require(seed not in seen,'duplicate trained batch');seen.add(seed)
            raw=(__import__('pathlib').Path(entry['batch'])/'report.json').read_bytes()
            r=make_report(summary,entry,json.loads(raw),hashlib.sha256(raw).hexdigest())
            for e in r['qwen_evidence']:
                if e['status']!='verified_training_example':continue
                plan=e['plan'];result.append(dict(seed=plan['seed'],turn=plan['turn'],team=plan['team'],root=plan['root_sha256'],generation=r['generation_before'],source_sha=r['source_report_sha256'],chosen_type=e['baseline']['action_type'],qwen_type=e['qwen_outcome']['action_type'],best_type=e['previous_best']['action_type'],chosen_loss=e['baseline']['terminal_loss_pct'],qwen_loss=e['qwen_outcome']['terminal_loss_pct'],best_loss=e['previous_best']['terminal_loss_pct'],vs_chosen=e['versus_baseline']['verdict'],vs_best=e['versus_previous_best']['verdict']))
    return result


def retrieve(records,root,turn,limit=5):
    return dict(total=len(records),vs_chosen=dict(Counter(r['vs_chosen'] for r in records)),vs_best=dict(Counter(r['vs_best'] for r in records)),examples=sorted(records,key=lambda r:(r['root']!=root,abs(r['turn']-turn),-r['seed']))[:limit])


def prompt(menu):
    teams={}
    for team,ps in menu['teams'].items():
        teams[team]=[]
        for p in ps:
            sc=p['scene'];candidates=[]
            for o in p['candidates']:
                raw=[round(100*v,2) for v in o['forecast'][8:10]]
                require(all(math.isfinite(v) for v in raw),'forecast finite')
                candidates.append(dict(id=o['id'],**sc['actions'][str(o['action'])],tactics=[round(v,3) for v in o['tactics']],pred_enemy_own_pct=raw,pred_out_of_range=any(v<0 or v>100 for v in raw)))
            tested=[dict(**sc['actions'][str(o['action'])],own_enemy_terminal_pct=o['terminal_loss_pct'],own_enemy_after_1_3_5=o['interval_loss_pct']) for o in p['tested']]
            teams[team].append(dict(side=p['side'],round=p['round'],values=p['values'],actor=sc['actor'],stacks=sc['stacks'],candidates=candidates,tested=tested,memory=p['memory']))
    return dict(stack_columns=list(FIELDS),tactical_columns=menu['tactical_columns'],hex_convention='index=15*y+x, zero based; end_hexes are engine edges, not full path',teams=teams)
