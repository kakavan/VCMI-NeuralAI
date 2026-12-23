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


# Castle's pinned creature definitions mark these upgraded units doubleWide.
DOUBLE_WIDE={'royalGriffin','champion','archangel'}
CASTLE=('halberdier','marksman','royalGriffin','crusader','zealot','champion','archangel')
MELEE=re.compile(r"^(ACTION \{BattleAction: side '0', stackNumber '\d+', actionType '8', actionSubtype '-1', target \{\d+,)(\d+)(,\}\} valid=1)(.*)$")
STACK_ROW=re.compile(r'(\d+):([01]):core:(\w+):(\d+)@(-?\d+)')

def canonical(line):
    # Preserve the existing ranged normalization. Melee may use either occupied
    # cell of the same living enemy; preserve the attacker's endpoint and stacks.
    line=SHOT.sub(r'\1\2\3',line)
    m=MELEE.fullmatch(line)
    if m is None or not m[4].startswith(' | '):return line
    clicked=int(m[2]);seen=set();hits=[]
    for token in m[4][3:].split(' | '):
        s=STACK_ROW.fullmatch(token)
        if s is None:return line
        uid,side,name,count,head=s.groups();uid=int(uid);side=int(side);count=int(count);head=int(head)
        if not (0<=uid<14 and uid not in seen and side==uid//7 and name==CASTLE[uid%7]):return line
        seen.add(uid)
        if not count:continue
        tail=head+(1 if side else -1) if name in DOUBLE_WIDE else head
        if not (0<=head<187 and 0<=tail<187 and head//17==tail//17 and 1<=head%17<=15 and 1<=tail%17<=15):return line
        if clicked in (head,tail):hits.append((side,head,tail))
    if seen!=set(range(14)) or len(hits)!=1:return line
    side,head,tail=hits[0]
    if side!=1 or head==tail or clicked!=tail:return line
    return m[1]+str(head)+m[3]+m[4]
