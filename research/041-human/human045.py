"""Map recorded native moves to legal graph actions; never choose ambiguous moves."""
import re

TYPES={5:2,6:0,7:1,8:3,9:4}

def need(ok,msg):
    if not ok: raise ValueError(msg)

def native_hex(h):
    need(type(h) is int and 0<=h<165,'graph hex range')
    return 17*(h//15)+h%15+1

def choose(step,facts):
    side=step['side'];kind=step['native_type'];actor=f"{side}:{step['actor']%7}"
    need(kind in TYPES and facts['actor']==actor,'recorded actor/type')
    targets=step['targets'];need(len(targets)=={5:1,6:0,7:0,8:2,9:1}[kind],'recorded target count')
    slots={s['id']:{native_hex(h) for h in s['hexes']} for s in facts['stacks']}
    target=None
    if kind in (8,9):
        token=targets[-1];hexid=int(token.split('@')[-1])
        hits=[k for k,v in slots.items() if k.startswith(f'{1-side}:') and hexid in v]
        need(len(hits)==1,'recorded enemy target not unique');target=hits[0]
        if '@' in token:need(int(token.split('@')[0])==7*(1-side)+int(target.split(':')[1]),'recorded target ID')
    ids=[]
    for key,a in facts['actions'].items():
        if a['type']!=TYPES[kind] or a['actor']!=actor or a['target']!=target:continue
        if kind in (5,8):
            hs=a['end_hexes'];need(hs,'action without endpoint')
            head=max(hs) if side==0 else min(hs)
            if native_hex(head)!=int(targets[0]):continue
        ids.append(int(key))
    need(len(ids)==1,f"recorded action not unique: step {step['step']} candidates {ids}")
    return ids[0]

SHOT=re.compile(r"^(ACTION \{BattleAction: side '0', stackNumber '\d+', actionType '9', actionSubtype '-1', target \{)\d+@(\d+,\}\} valid=1)(.*)$")

def canonical(line):
    # Native AI writes unit@hex for ranged attack; original human writes hex.
    # Keep exact target hex, other action fields and all pre-action stacks.
    return SHOT.sub(r'\1\2\3',line)
