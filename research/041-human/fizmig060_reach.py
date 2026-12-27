#!/usr/bin/env python3
"""FIZMIG060: static empty-terrain B13 reachability. Native menu is oracle.
No certification for future moving stacks, non-B13 obstacles, or specials.
"""
from collections import deque,Counter
from fizmig058_sequence import facts,need
import hashlib,json
FLY={'royalGriffin','archangel'}
CREATURES={'halberdier','marksman','royalGriffin','crusader','zealot','champion','archangel'}
def predict(c,edges):
    s=facts(c);a=s[c['actor']];side=int(a['id'][0]);wide=len(a['hexes'])==2
    need(all(v['creature'] in CREATURES for v in s.values()),'B13 creature scope')
    need(len(a['hexes']) in (1,2),'footprint size')
    head=max(a['hexes']) if side==0 else min(a['hexes']);adj=[set() for _ in range(165)]
    for x,y in edges:
        need(0<=x<165 and 0<=y<165 and x!=y,'hex edge')
        adj[x].add(y)
    need(all(x in adj[y] for x in range(165) for y in adj[x]),'symmetric adjacency')
    occ={h for v in s.values() if v['id']!=a['id'] for h in v['hexes']}
    def footprint(h):
        t=h-1 if side==0 else h+1
        if wide and not (0<=t<165 and t//15==h//15):return None
        return tuple(sorted((h,t))) if wide else (h,)
    def allowed(h):
        p=footprint(h);return p is not None and not occ.intersection(p)
    need(allowed(head) and footprint(head)==tuple(sorted(a['hexes'])),'initial footprint')
    q=deque([head]);dist={head:0}
    while q:
        x=q.popleft()
        if dist[x]>=a['Speed']:continue
        for y in adj[x]:
            if y not in dist and (a['creature'] in FLY or allowed(y)):
                dist[y]=dist[x]+1;q.append(y)
    reachable={footprint(h) for h in dist if allowed(h)}
    move=reachable-{tuple(sorted(a['hexes']))}
    melee={(k,p) for k,v in s.items() if k[0]!=a['id'][0] for p in reachable if any(y in adj[x] for x in p for y in v['hexes'])}
    return dict(move=[list(p) for p in sorted(move)],melee=[[k,list(p)] for k,p in sorted(melee)],
                flyer=a['creature'] in FLY,wide=wide,creature=a['creature'])
def compare(c):
    p=predict(c,c['adjacency']);need(p==c['reach_prediction'],'pre-action reach prediction')
    menu=c['legal_menu'];need(all(x['actor']==c['actor'] for x in menu),'menu actor')
    pm={tuple(x) for x in p['move']};om={tuple(x['end_hexes']) for x in menu if x['type']==2}
    pr={(k,tuple(v)) for k,v in p['melee']};orr={(x['target'],tuple(x['end_hexes'])) for x in menu if x['type']==3}
    delta=dict(extra_move=sorted(pm-om),missing_move=sorted(om-pm),extra_melee=sorted(pr-orr),missing_melee=sorted(orr-pr))
    ok=not any(delta.values())
    pos=dict(actor=c['actor'],stacks=sorted(c['stacks'],key=lambda x:x['id']),adjacency=c['adjacency'])
    return dict(step=c['step'],request_sha256=c['request_sha256'],status='PASS' if ok else 'MISMATCH',
                position_sha256=hashlib.sha256(json.dumps(pos,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest(),
                flyer=p['flyer'],wide=p['wide'],creature=p['creature'],side=c['side'],
                predicted_move=len(pm),native_move=len(om),predicted_melee=len(pr),native_melee=len(orr),**delta)
def summary(rows):
    return dict(observations=len(rows),passed=sum(r['status']=='PASS' for r in rows),mismatch=sum(r['status']=='MISMATCH' for r in rows),
                distinct_positions=len({r['position_sha256'] for r in rows}),creatures=dict(Counter(r['creature'] for r in rows)),
                flyers=sum(r['flyer'] for r in rows),ground=sum(not r['flyer'] for r in rows),wide=sum(r['wide'] for r in rows),
                single=sum(not r['wide'] for r in rows),sides=dict(Counter(str(r['side']) for r in rows)),
                native_move=sum(r['native_move'] for r in rows),native_melee=sum(r['native_melee'] for r in rows),
                mismatch_footprints={k:sum(len(r[k]) for r in rows) for k in ('extra_move','missing_move','extra_melee','missing_melee')})
