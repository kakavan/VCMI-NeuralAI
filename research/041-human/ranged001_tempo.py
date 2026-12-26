#!/usr/bin/env python3
"""RANGED001 R1: speed-relative wait/strike/withdraw and optional second raider.
Distance envelopes are conservative geometric proxies, not engine reachability."""
from ranged001_policy import Strategy,slot,side,stack_map,alive_shooters,hp,gap,depth,need,SHOOTERS

def envelope(v,hexes,d):
    # One extra hex for contact, one more for a possible double-wide shift.
    return gap(v['hexes'],hexes,d)<=v['Speed']+1+int(len(v['hexes'])>1)
def risk(hexes,actor,stacks,d):
    s=side(actor);v=stacks[actor];speed=v['Speed']
    enemies=[x for k,x in stacks.items() if side(k)!=s]
    allies=[x for k,x in stacks.items() if side(k)==s and k!=actor and slot(k) not in SHOOTERS]
    slower=[];fast=[];uncovered=[];coverage={}
    for e in enemies:
        if not envelope(e,hexes,d):continue
        if e['Speed']<speed:slower.append(e['id']);continue
        fast.append(e['id'])
        # Possible contact cells, ignoring occupancy/path obstacles. A slower ally's
        # counterattack is only geometrically plausible, not guaranteed next turn.
        cells=[h for h in range(165) if min(int(d[h][x]) for x in hexes)==1
               and envelope(e,[h],d)]
        supported=sum(any(envelope(a,[h],d) for a in allies) for h in cells)
        coverage[e['id']]=supported/len(cells) if cells else 0.
        if not cells or supported!=len(cells):uncovered.append(e['id'])
    return dict(slower=slower,fast=fast,uncovered_fast=uncovered,support_coverage=coverage,
        slower_hp=sum(hp(stacks[k]) for k in slower),
        uncovered_fast_hp=sum(hp(stacks[k]) for k in uncovered),
        fast_hp=sum(hp(stacks[k]) for k in fast))

class TempoStrategy:
    def __init__(self,variant,s):
        need(variant in ('tempo','team') and s in (0,1),'tempo strategy')
        self.variant=variant;self.side=s;self.hold=Strategy('hold',s)
        self.homes={};self.waited={};self.pending={};self.roles={}
        self.last_raid={};self.withdraw_intent={};self.withdrawn={};self.pursuers={}
    def choose(self,row,hist,z,t,facts,d,base):
        stacks=stack_map(facts);actor=facts['actor'];s=row['side'];rnd=row['round']
        ids=row['legal_ids'];actions=facts['actions'];i={a:n for n,a in enumerate(ids)}
        if not self.homes:
            self.homes={k:tuple(v['hexes']) for k,v in stacks.items() if side(k)==self.side}
        need(actor in stacks and base in ids,'actor/menu')
        v=stacks[actor];speed=v['Speed']
        need(all(type(w['Speed']) is int and w['Speed']>0 and isinstance(w['State'],str) for w in stacks.values()),'speed/state contract')
        # Remove lost raiders, but never invent a completed withdrawal.
        self.pending={k:n for k,n in self.pending.items() if k in stacks}
        # Confirm actual positions on the next observed decision, not just a planned move.
        for k,end in self.withdraw_intent.items():
            if k in stacks and set(stacks[k]['hexes'])==set(end):
                self.withdrawn[k]=rnd
        self.withdraw_intent.clear()
        self.withdrawn={k:r for k,r in self.withdrawn.items() if k in stacks and rnd-r<=1}
        self.pursuers={k:v for k,v in self.pursuers.items() if k in stacks and rnd-v['round']<=1}
        own=alive_shooters(stacks,s,True);foes=alive_shooters(stacks,1-s,True)
        enemy=[w for k,w in stacks.items() if side(k)!=s]
        eligible=sorted([w for k,w in stacks.items() if side(k)==self.side and slot(k) not in SHOOTERS
                         and any(w['Speed']>e['Speed'] for e in enemy)],
                        key=lambda w:(-w['Speed'],w['id']))
        # Keep a raider assignment for the current round; choose from actual speed,
        # not fixed creature names. At most one extra stack, and only while a
        # primary raider exists. An active return is never cancelled by reassignment.
        if s==self.side and rnd not in self.roles:
            self.roles[rnd]=[w['id'] for w in eligible[:(2 if self.variant=='team' else 1)]]
        roles=self.roles.get(rnd,[])
        before=dict(self.pending)
        detail=None
        def kind(a):return actions[str(a)]['type']
        def dest(a):return actions[str(a)]['end_hexes'] or v['hexes']
        def th(a):return float(t[i[a]][5])+float(t[i[a]][6])
        def dist_home(a):return gap(dest(a),self.homes[actor],d)
        def result(a,reason,detail=None):
            note=self.hold.choose(row,hist,z,t,facts,d,base) # only observation; HOLD has no raid state
            note.update(chosen=a,reason=reason,override=a!=base,action=actions[str(a)],
                        pending_before=actor in before,pending_after=actor in self.pending,
                        tempo=dict(roles=roles,home=list(self.homes.get(actor,())),speed=speed,queue=v['Queue'],
                            state=v['State'],waited_round=self.waited.get(actor),pending_since=self.pending.get(actor),
                            risk=detail))
            return note
        def fallback(reason=None):
            note=self.hold.choose(row,hist,z,t,facts,d,base)
            if reason:
                # Preserve actual HOLD action; separate reason explains raid rejection.
                note['reason']=reason+'__'+note['reason']
            note.update(pending_before=actor in before,pending_after=actor in self.pending,
                tempo=dict(roles=roles,home=list(self.homes.get(actor,())),speed=speed,queue=v['Queue'],
                    state=v['State'],waited_round=self.waited.get(actor),pending_since=self.pending.get(actor),risk=None))
            return note
        if s!=self.side:
            note=fallback()
            target=note['action']['target']
            if note['action']['type']==3 and target in self.withdrawn:
                self.pursuers[actor]=dict(target=target,round=rnd)
            return note
        if rnd>=18:return fallback()
        if actor in self.pending:
            old=gap(v['hexes'],self.homes[actor],d)
            if old<=1:del self.pending[actor]
            else:
                moves=[a for a in ids if kind(a)==2 and actions[str(a)]['end_hexes'] and dist_home(a)<old]
                if not moves:return fallback('tempo_return_blocked')
                risks={a:risk(dest(a),actor,stacks,d) for a in moves}
                # First escape slower enemies, then avoid unsupported fast
                # pursuers, then get as close to home as the legal move permits.
                a=min(moves,key=lambda a:(risks[a]['slower_hp'],risks[a]['uncovered_fast_hp'],
                    int(dist_home(a)>1),dist_home(a),risks[a]['fast_hp'],th(a),-float(t[i[a]][4]),a))
                # Keep pending until an actual later observation proves home arrival.
                self.withdraw_intent[actor]=list(dest(a))
                return result(a,'tempo_return_home' if dist_home(a)<=1 else 'tempo_return_partial',risks[a])
        # A slower supporting melee stack may punish an actual pursuer,
        # but only using a currently legal attack without abandoning the home zone.
        if own and slot(actor) not in SHOOTERS:
            intercept=[a for a in ids if kind(a)==3 and actions[str(a)]['target'] in self.pursuers
                       and speed<stacks[actions[str(a)]['target']]['Speed'] and depth(dest(a),s)<=5]
            if intercept:
                a=max(intercept,key=lambda a:(float(z[i[a]][8]),-float(z[i[a]][9]),-th(a),-a))
                return result(a,'tempo_pursuer_intercept')
        if actor not in roles or not own or not foes:return fallback()
        if self.last_raid.get(actor)==rnd:return fallback('tempo_already_raided')
        # If already home after a return at this activation, the actual observed
        # state and legal WAIT determine whether a new sortie is possible.
        wait=[a for a in ids if kind(a)==0]
        if self.waited.get(actor)!=rnd and wait:
            self.waited[actor]=rnd;return result(min(wait),'tempo_wait')
        if self.waited.get(actor)!=rnd:return fallback('tempo_no_wait')
        # Same-round delayed activation, legal target, geometrically plausible
        # next-turn retreat. Equal-speed and faster enemies are explicit risks.
        foe_ids={w['id'] for w in foes if speed>w['Speed']}
        attacks=[a for a in ids if kind(a)==3 and actions[str(a)]['target'] in foe_ids
                 and actions[str(a)]['end_hexes'] and dist_home(a)<=speed+1]
        if not attacks:return fallback('tempo_no_reachable_raid')
        risks={a:risk(dest(a),actor,stacks,d) for a in attacks}
        remaining=[w for w in enemy if 'A' in w['State'] and type(w['Queue']) is int and w['Queue']>v['Queue']]
        def before_return(a):
            reachable={e['id'] for e in remaining if envelope(e,dest(a),d)}
            return sum(hp(stacks[k]) for k in reachable)
        # Second stack may raid only if the primary has actually waited or
        # raided this round. Faster enemy exposure remains a separate cost.
        if len(roles)>1 and actor==roles[1]:
            lead=roles[0]
            if lead not in stacks or self.waited.get(lead)!=rnd:return fallback('tempo_no_coordinated_lead')
            # Avoid a secondary sortie that is still in reach of a slower
            # enemy scheduled after it, unless there is no such exposure.
            # Do not assume the primary's future attack will remove a threat.
            attacks=[a for a in attacks if before_return(a)==0]
            if not attacks:return fallback('tempo_secondary_late_threat')
        a=min(attacks,key=lambda a:(before_return(a),risks[a]['uncovered_fast_hp'],
            hp(stacks[actions[str(a)]['target']]),risks[a]['fast_hp'],th(a),dist_home(a),-float(z[i[a]][8]),a))
        self.pending[actor]=rnd;self.last_raid[actor]=rnd
        self.withdrawn.pop(actor,None)
        detail=dict(risks[a],remaining_current_round=[e['id'] for e in remaining],
                    reachable_before_round_end_hp=before_return(a),return_distance=dist_home(a))
        return result(a,'tempo_shooter_raid',detail)

def make_strategy(variant,s):
    return TempoStrategy(variant,s) if variant in ('tempo','team') else Strategy(variant,s)
