#!/usr/bin/env python3
"""RANGED001: explicitly stateful Castle ranged-superiority policy. Observation only."""
from collections import Counter
VARIANTS=('control','raid','hold','ranged')
SHOOTERS=(1,4)
def slot(label):return int(label.split(':')[1])
def side(label):return int(label.split(':')[0])
def need(ok,msg):
    if not ok:raise ValueError(msg)
def depth(hexes,s):
    return max(h%15 if s==0 else 14-h%15 for h in hexes)
def gap(a,b,d):
    return min(int(d[h][k]) for h in a for k in b)
def stack_map(facts):
    return {s['id']:dict(s,**dict(zip(facts['stack_columns'],s['stats']))) for s in facts['stacks']}
def alive_shooters(stacks,s,ammo=False):
    return [v for k,v in stacks.items() if side(k)==s and slot(k) in SHOOTERS and (not ammo or (v['Shots'] or 0)>0)]
def hp(v):return (v['Qty']-1)*v['HP']+v['HP left']
class Strategy:
    def __init__(self,variant,s):
        need(variant in VARIANTS and ((s==-1)==(variant=='control')) and s in (-1,0,1),'strategy identity')
        self.variant=variant;self.side=s;self.home=None;self.pending=False;self.waited=None
    def choose(self,row,hist,z,t,facts,d,base):
        s=row['side'];rnd=row['round'];actor=facts['actor'];stacks=stack_map(facts)
        ids=row['legal_ids'];actions=facts['actions'];i={a:n for n,a in enumerate(ids)}
        need(actor in stacks and base in ids and set(actions)==set(map(str,ids)),'observed menu')
        if self.home is None and self.side>=0:
            angel=stacks.get(f'{self.side}:6')
            need(angel is not None,'initial archangel absent');self.home=tuple(angel['hexes'])
        guard=rnd>=18 or (len(hist)>=8 and all(v['values']==row['values'] for v in hist[-8:]))
        def kind(a):return actions[str(a)]['type']
        def dest(a):return actions[str(a)]['end_hexes'] or stacks[actor]['hexes']
        def target(a):return actions[str(a)]['target']
        def threat(a):return float(t[i[a]][5])+float(t[i[a]][6])
        def rank(a):return (float(z[i[a]][8]),-float(z[i[a]][9]),-a)
        def select(pool,key=rank):
            return max(pool,key=key) if pool else None
        def stay(reason):
            pool=[a for a in ids if kind(a)==1]
            if not pool:pool=[a for a in ids if kind(a)==0]
            a=select(pool)
            return (a,reason) if a is not None else (base,'stationary_unavailable')
        def local_attack():
            own=alive_shooters(stacks,s)
            pool=[]
            for a in ids:
                if kind(a)!=3 or target(a) not in stacks:continue
                enemy=stacks[target(a)]['hexes']
                close=depth(enemy,s)<=5 or any(gap(enemy,v['hexes'],d)<=2 for v in own)
                if slot(actor) in SHOOTERS:close=gap(stacks[actor]['hexes'],enemy,d)<=1
                if close and depth(dest(a),s)<=5:pool.append(a)
            return select(pool)
        def decide():
            if s!=self.side:return base,'base_opponent' if self.side>=0 else 'base_control'
            if rnd>=18:return base,'round18_safety_release'
            own=alive_shooters(stacks,s,True);foes=alive_shooters(stacks,1-s,True)
            foe_ids={v['id'] for v in foes};hold=self.variant in ('hold','ranged');raid=self.variant in ('raid','ranged')
            # Finish a raid before beginning another, even if the last enemy shooter died.
            if slot(actor)==6 and raid and self.pending:
                oldgap=gap(stacks[actor]['hexes'],self.home,d)
                if oldgap<=1:self.pending=False
                else:
                    moves=[a for a in ids if kind(a)==2 and gap(dest(a),self.home,d)<oldgap]
                    if moves:
                        a=min(moves,key=lambda a:(gap(dest(a),self.home,d),threat(a),-float(t[i[a]][4]),-float(z[i[a]][8]),a))
                        if gap(dest(a),self.home,d)<=1:self.pending=False
                        return a,'raid_return_home' if not self.pending else 'raid_return_partial'
                    a=local_attack()
                    return (a,'raid_return_blocked_local_attack') if a is not None else stay('raid_return_blocked')
            if not own:return base,'no_own_ammo_release'
            if slot(actor)==6 and raid and foes:
                wait=[a for a in ids if kind(a)==0]
                if self.waited!=rnd and wait:
                    self.waited=rnd;return min(wait),'raid_wait'
                if self.waited==rnd:
                    attacks=[a for a in ids if kind(a)==3 and target(a) in foe_ids]
                    if attacks:
                        a=min(attacks,key=lambda a:(hp(stacks[target(a)]),threat(a),gap(dest(a),self.home,d),-float(z[i[a]][8]),a))
                        self.pending=gap(dest(a),self.home,d)>1
                        return a,'raid_shooter'
                a=local_attack()
                return (a,'raid_local_intercept') if a is not None else stay('raid_no_legal_shooter_attack')
            if not hold:return base,'base_raid_only'
            if slot(actor) in SHOOTERS:
                shots=[a for a in ids if kind(a)==4]
                focus=[a for a in shots if target(a) in foe_ids]
                if focus:return min(focus,key=lambda a:(hp(stacks[target(a)]),-float(z[i[a]][8]),float(z[i[a]][9]),a)),'shoot_enemy_shooter'
                if shots:return select(shots),'shoot_other'
                a=local_attack()
                return (a,'shooter_local_melee') if a is not None else stay('shooter_hold_blocked')
            a=local_attack()
            if a is not None:return a,'guard_intercept'
            # Cover is a geometric proxy; do not advance merely for a higher network forecast.
            cover=[a for a in ids if kind(a)==2 and depth(dest(a),s)<=4
                and any(gap(dest(a),v['hexes'],d)<=2 for v in own) and float(t[i[a]][8])>0]
            if cover:return select(cover,lambda a:(float(t[i[a]][8]),-threat(a),float(t[i[a]][4]),-a)),'guard_cover'
            return stay('guard_hold')
        pending_before=self.pending
        chosen,reason=decide()
        need(chosen in ids,'illegal strategy action')
        return dict(chosen=chosen,reason=reason,baseline=base,base_guard=guard,override=chosen!=base,
            pending_before=pending_before,pending_after=self.pending,actor=actor,side=s,round=rnd,
            action=actions[str(chosen)],values=row['values'],
            stacks=[dict(id=v['id'],qty=v['Qty'],hp=hp(v),shots=v['Shots'] or 0,hexes=v['hexes']) for v in stacks.values()])
