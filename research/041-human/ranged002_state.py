#!/usr/bin/env python3
"""Explicit tactic-memory transport and intervention semantics, no engine dependencies."""
import copy,json
from ranged001_policy import Strategy,slot,side,stack_map,alive_shooters,gap,need
from ranged001_tempo import TempoStrategy,make_strategy,risk

def dump(obj):
    d=copy.deepcopy(obj.__dict__)
    if isinstance(obj,TempoStrategy):d['hold']=dump(obj.hold)
    return json.loads(json.dumps(d,sort_keys=True,allow_nan=False))

def restore(data):
    d=copy.deepcopy(data);obj=make_strategy(d['variant'],d['side'])
    need(set(d)==set(obj.__dict__),'tactic memory schema')
    if isinstance(obj,TempoStrategy):
        d['hold']=restore(d['hold']);d['roles']={int(k):v for k,v in d['roles'].items()}
    obj.__dict__.update(d)
    need(dump(obj)==data,'tactic memory roundtrip')
    return obj

def category(note):
    r=note['reason']
    if r in ('raid_wait','tempo_wait'):return 'wait'
    if r in ('raid_shooter','tempo_shooter_raid'):
        roles=note.get('tempo',{}).get('roles',[])
        return 'secondary' if len(roles)>1 and note['actor']==roles[1] else 'raid'
    if r in ('raid_return_home','raid_return_partial','tempo_return_home','tempo_return_partial'):return 'return'
    if r=='tempo_pursuer_intercept':return 'pursuit'
    if r.endswith('guard_cover') or r.endswith('guard_intercept'):return 'cover'
    return None

def menu(note,row,facts,z,t,d,pre):
    """Fixed ranking by observed geometry/forecast only, no terminal results."""
    cat=category(note);actor=facts['actor'];s=row['side']
    if cat is None or s!=pre['side']:return []
    stacks=stack_map(facts);v=stacks[actor];ids=row['legal_ids'];actions=facts['actions'];i={a:n for n,a in enumerate(ids)}
    base=note['chosen'];selected=[dict(action=base,role='recorded_strategy')]
    def kind(a):return actions[str(a)]['type']
    def target(a):return actions[str(a)]['target']
    def dest(a):return actions[str(a)]['end_hexes'] or v['hexes']
    def th(a):return float(t[i[a]][5])+float(t[i[a]][6])
    def forecast(a):return (-float(z[i[a]][8]),float(z[i[a]][9]),a)
    def add(pool,role,key):
        used={x['action'] for x in selected};pool=[a for a in pool if a not in used]
        if pool and len(selected)<4:selected.append(dict(action=min(pool,key=key),role=role))
    attacks=[a for a in ids if kind(a)==3];moves=[a for a in ids if kind(a)==2 and actions[str(a)]['end_hexes']]
    shooters={w['id'] for w in alive_shooters(stacks,1-s,True)}
    raid=[a for a in attacks if target(a) in shooters]
    defense=[a for a in ids if kind(a)==1];wait=[a for a in ids if kind(a)==0]
    home=pre.get('homes',{}).get(actor) or pre.get('home') or v['hexes']
    def hd(a):return gap(dest(a),home,d)
    if cat in ('raid','secondary'):
        same=[a for a in raid if target(a)==target(base)]
        add(same,'same_target_safer_position',lambda a:(th(a),hd(a),*forecast(a)))
        add([a for a in raid if target(a)!=target(base)],'different_shooter',lambda a:(th(a),hd(a),*forecast(a)))
        add(defense,'skip_raid_defend',forecast)
        add(same,'same_target_other_position',lambda a:(hd(a),th(a),*forecast(a)))
    elif cat=='wait':
        add(raid,'immediate_shooter_attack',lambda a:(th(a),hd(a),*forecast(a)))
        add(defense,'hold_without_wait',forecast)
        add(attacks,'immediate_melee',forecast)
        add(moves,'support_move',lambda a:(hd(a),th(a),*forecast(a)))
    elif cat=='return':
        closer=[a for a in moves if hd(a)<gap(v['hexes'],home,d)]
        risks={a:risk(dest(a),actor,stacks,d) for a in closer}
        add(closer,'withdraw_toward_home',lambda a:(hd(a),th(a),*forecast(a)))
        add(closer,'withdraw_outside_slow_reach',lambda a:(risks[a]['slower_hp'],risks[a]['uncovered_fast_hp'],hd(a),*forecast(a)))
        add(attacks,'attack_instead_of_retreat',forecast)
        add(defense,'defend_instead_of_retreat',forecast)
    else:
        add(defense,'hold_position',forecast)
        add([a for a in attacks if target(a)==target(base)],'same_target_other_position',lambda a:(th(a),*forecast(a)))
        add([a for a in moves if float(t[i[a]][8])>0],'cover_shooters',lambda a:(-float(t[i[a]][8]),th(a),*forecast(a)))
        add(attacks,'other_intercept',forecast)
        add(wait,'wait_for_intercept',forecast)
    return selected if len(selected)>=2 else []

def override(pre,natural,row,facts,z,t,d,aid,hist=()):
    """Execute the chosen legal action through a one-action policy menu.
    Explicitly reconcile raid/return memory for forced cross-intent choices.
    This is a declared intervention protocol, not an ordinary policy decision."""
    obj=restore(pre);ids=row['legal_ids'];need(aid in ids,'forced legal action')
    cat=category(natural)
    if cat is None:
        # Ordinary opponent actions are deliberately outside the own-side
        # tactic categories. RANGED003 can intervene here, too. Re-evaluate
        # from pre-decision memory with the actual forced action so that
        # opponent pursuit bookkeeping never follows the rejected move.
        need(row['side']!=pre['side'] and natural['reason'] in ('base_opponent','base_control'),
             'uncategorized own-side intervention')
        cat='enemy_response'
    i=ids.index(aid);action=facts['actions'][str(aid)]
    small=dict(row,legal_ids=[aid],action_types={str(aid):action['type']})
    fs=dict(facts,actions={str(aid):action})
    note=obj.choose(small,hist,z[i:i+1],t[i:i+1],fs,d,aid)
    need(note['chosen']==aid and note['action']==action,'singleton policy mismatch')
    actor=facts['actor'];rnd=row['round'];k=action['type']
    stacks=stack_map(facts);v=stacks[actor];dest=action['end_hexes'] or v['hexes']
    shooter_ids={x['id'] for x in alive_shooters(stacks,1-row['side'],True)}
    sortie=cat in ('wait','raid','secondary') and k==3 and action['target'] in shooter_ids
    if isinstance(obj,TempoStrategy):
        if cat in ('wait','raid','secondary'):
            if sortie:
                obj.pending[actor]=rnd;obj.last_raid[actor]=rnd;obj.withdrawn.pop(actor,None)
            else:
                # The selected attack did not happen; retain a genuine earlier pending return only.
                for field in ('pending','last_raid'):
                    dct=getattr(obj,field)
                    if actor in pre[field]:dct[actor]=pre[field][actor]
                    else:dct.pop(actor,None)
            if k==0:obj.waited[actor]=rnd
        if cat=='return':
            if actor in pre['pending']:obj.pending[actor]=pre['pending'][actor]
            if k==2:obj.withdraw_intent[actor]=list(dest)
            else:obj.withdraw_intent.pop(actor,None)
    elif isinstance(obj,Strategy):
        if cat in ('wait','raid') and slot(actor)==6:
            if sortie:obj.pending=gap(dest,obj.home,d)>1
            else:obj.pending=pre['pending']
            if k==0:obj.waited=rnd
        if cat=='return' and slot(actor)==6:
            obj.pending=gap(dest,obj.home,d)>1 if k==2 else pre['pending']
    note.update(reason='forced_'+cat,baseline=natural['baseline'],override=aid!=natural['baseline'],
        natural_action=natural['chosen'],natural_reason=natural['reason'],action=action,
        base_guard=natural['base_guard'],pending_before=natural['pending_before'],
        pending_after=(actor in obj.pending if isinstance(obj,TempoStrategy) else obj.pending))
    if sortie:note['reason']='forced_shooter_raid'
    return obj,note
