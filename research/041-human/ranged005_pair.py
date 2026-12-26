#!/usr/bin/env python3
"""RANGED005: two-sided policy state and bounded single-action interventions."""
from ranged004_pair import Pair
from ranged002_state import dump,restore,category,override
from ranged001_policy import need,slot,stack_map,alive_shooters

def memory(pair):
    return {str(i):dump(v) for i,v in enumerate(pair.sides)}
def restore_pair(names,state):
    p=Pair(*names)
    need(set(state)=={'0','1'},'two-sided memory')
    for i,v in enumerate(p.sides):
        need((state[str(i)]['variant'],state[str(i)]['side'])==(v.variant,v.side),'memory policy identity')
    p.sides=tuple(restore(state[str(i)]) for i in (0,1))
    need(memory(p)==state,'pair roundtrip')
    return p

def select(notes):
    """First qualifying actual activation per category, regardless of terminal results."""
    out=[]
    for label in ('griffin_support','attacker_raid','defender_raid','attacker_shoot'):
        for n in notes[:-1]:
            if n['step']<=1 or n['round']!=1:continue
            s=n['side'];a=n['action'];actor=n['actor']
            ok=(s==0 and slot(actor)==2 and a['type'] in (0,1,2)) if label=='griffin_support' else (
                s==(0 if label=='attacker_raid' else 1) and n['reason'] in ('raid_shooter','tempo_shooter_raid') and a['type']==3) if label in ('attacker_raid','defender_raid') else (
                s==0 and slot(actor) in (1,4) and a['type']==4)
            if ok:
                out.append(dict(label=label,step=n['step'],side=s,actor=actor,baseline=n['chosen'],target=a['target']))
                break
    need(len({x['step'] for x in out})==len(out),'duplicate selected step')
    return sorted(out,key=lambda x:x['step'])

def menu(root,note,row,facts,z,t):
    ids=row['legal_ids'];actions=facts['actions'];i={a:k for k,a in enumerate(ids)}
    base=note['chosen'];a0=actions[str(base)];used={base};out=[]
    def rank(a):return (-float(z[i[a]][8]),float(z[i[a]][9]),a)
    def add(pool,role,key=rank):
        pool=[a for a in pool if a not in used]
        if pool:
            aid=min(pool,key=key);used.add(aid);out.append(dict(action=aid,role=role))
    shooter_ids={v['id'] for v in alive_shooters(stack_map(facts),1-row['side'],True)}
    if root['label'].endswith('_raid'):
        add([a for a in ids if actions[str(a)]['type']==3 and actions[str(a)]['target']==a0['target']],
            'same_target_other_footprint',lambda a:(float(t[i[a]][5])+float(t[i[a]][6]),*rank(a)))
        add([a for a in ids if actions[str(a)]['type']==3 and actions[str(a)]['target'] in shooter_ids and actions[str(a)]['target']!=a0['target']],
            'other_shooter')
    elif root['label']=='attacker_shoot':
        add([a for a in ids if actions[str(a)]['type']==4 and actions[str(a)]['target'] in shooter_ids and actions[str(a)]['target']!=a0['target']],'other_shooter')
        add([a for a in ids if actions[str(a)]['type']==4 and actions[str(a)]['target']!=a0['target']],'other_shot')
    else:
        add([a for a in ids if actions[str(a)]['type']==2 and float(t[i[a]][8])>0],
            'cover_move',lambda a:(-float(t[i[a]][8]),*rank(a)))
        add([a for a in ids if actions[str(a)]['type'] in (0,1)],'wait_or_defend')
    return out

def force(pair,pre,natural,row,hist,z,t,facts,d,aid):
    """Restore both pre-action memories; observer sees the selected actual action."""
    p=restore_pair(pair.names,pre);s=row['side'];ids=row['legal_ids'];need(aid in ids,'forced legal action')
    need(aid!=natural['chosen'],'nonintervention')
    a=facts['actions'][str(aid)];i=ids.index(aid)
    if category(natural) is not None:
        obj,n=override(pre[str(s)],natural,row,facts,z,t,d,aid,hist)
    else:
        # Same-type shooter choice or a non-raid support decision. Use
        # singleton policy observation, never copy rejected natural memory.
        need((natural['action']['type']==4 and a['type']==4) or
             (natural['action']['type'] in (0,1,2) and a['type'] in (0,1,2)),
             'unsupported ordinary intervention')
        obj=p.sides[s]
        small=dict(row,legal_ids=[aid],action_types={str(aid):a['type']})
        fs=dict(facts,actions={str(aid):a})
        n=obj.choose(small,hist,z[i:i+1],t[i:i+1],fs,d,aid)
    need(n['chosen']==aid and n['action']==a,'forced action semantics')
    obs=p.sides[1-s].choose(row,hist,z,t,facts,d,aid)
    need(obs['chosen']==aid,'observer changed forced action')
    p.sides=tuple(obj if i==s else p.sides[i] for i in (0,1))
    n.update(reason='forced_'+(category(natural) or 'ordinary'),natural_reason=natural['reason'],
             natural_action=natural['chosen'],baseline=natural['baseline'],override=aid!=natural['baseline'],
             policies=list(p.names),policy=p.names[s],observer_reason=obs['reason'],memory=memory(p))
    return p,n
