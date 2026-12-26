#!/usr/bin/env python3
import unittest
from ranged001_policy import Strategy
from ranged001_tempo import TempoStrategy,risk
COLS=['Qty','HP','HP left','Shots','Speed','Queue','State']
def setup(actor='0:6',round=1,angel_hex=15,enemy=True,own=True):
    stacks=[dict(id='0:6',hexes=[angel_hex],stats=[5,250,250,0,18,0,'WAR']),
        dict(id='0:5',hexes=[16],stats=[10,100,100,0,9,2,'WAR']),
        dict(id='1:6',hexes=[29],stats=[5,250,250,0,18,1,'WAR'])]
    if own:stacks.append(dict(id='0:1',hexes=[0],stats=[70,10,10,24,6,8,'WAR']))
    if enemy:stacks.append(dict(id='1:1',hexes=[14],stats=[70,10,10,24,6,8,'WAR']))
    actions={'10':dict(type=0,actor=actor,target=None,end_hexes=[]),
        '11':dict(type=1,actor=actor,target=None,end_hexes=[]),
        '12':dict(type=2,actor=actor,target=None,end_hexes=[15]),
        '13':dict(type=2,actor=actor,target=None,end_hexes=[28]),
        '14':dict(type=3,actor=actor,target='1:1' if enemy else '1:6',end_hexes=[13]),
        '15':dict(type=4,actor=actor,target='1:1' if enemy else '1:6',end_hexes=[])}
    row=dict(side=0,round=round,values=[500,500],legal_ids=list(map(int,actions)),action_types={k:v['type'] for k,v in actions.items()})
    f=dict(actor=actor,stack_columns=COLS,stacks=stacks,actions=actions)
    d=[[abs(a%15-b%15)+abs(a//15-b//15) for b in range(165)] for a in range(165)]
    return row,[],[[0.]*10]*6,[[0.]*19]*6,f,d,14
class Test(unittest.TestCase):
    def test_wait_raid_return(self):
        p=Strategy('ranged',0)
        self.assertEqual(p.choose(*setup())['reason'],'raid_wait')
        q=p.choose(*setup());self.assertEqual(q['chosen'],14);self.assertTrue(p.pending)
        q=p.choose(*setup(round=2,angel_hex=13));self.assertEqual(q['chosen'],12);self.assertEqual(q['reason'],'raid_return_home')
        self.assertFalse(p.pending)
    def test_hold_shoot(self):
        p=Strategy('hold',0)
        self.assertEqual(p.choose(*setup(actor='0:5'))['chosen'],11)
        self.assertEqual(p.choose(*setup(actor='0:1'))['reason'],'shoot_enemy_shooter')
        self.assertEqual(p.choose(*setup(actor='0:1',enemy=False))['reason'],'shoot_other')
    def test_release(self):
        self.assertEqual(Strategy('ranged',0).choose(*setup(own=False))['reason'],'no_own_ammo_release')
        self.assertEqual(Strategy('ranged',0).choose(*setup(round=18))['reason'],'round18_safety_release')
    def test_control(self):
        self.assertEqual(Strategy('control',-1).choose(*setup())['chosen'],14)
    def test_opponent(self):
        p=Strategy('ranged',1)
        args=list(setup())
        q=p.choose(*args);self.assertEqual(q['reason'],'base_opponent');self.assertEqual(q['chosen'],14)
    def test_tempo_wait_raid_return(self):
        p=TempoStrategy('tempo',0)
        self.assertEqual(p.choose(*setup())['reason'],'tempo_wait')
        q=p.choose(*setup());self.assertEqual(q['reason'],'tempo_shooter_raid')
        self.assertIn('0:6',p.pending)
        q=p.choose(*setup(round=2,angel_hex=13))
        self.assertIn(q['reason'],('tempo_return_home','tempo_return_partial'))
        self.assertIn('0:6',p.pending) # no premature claim of return
        p.choose(*setup(round=3,angel_hex=15))
        self.assertNotIn('0:6',p.pending)
    def test_two_raiders_and_slow_risk(self):
        p=TempoStrategy('team',0)
        p.choose(*setup())
        q=p.choose(*setup(actor='0:5'))
        self.assertEqual(q['tempo']['roles'],['0:6','0:5'])
        self.assertEqual(q['reason'],'tempo_wait')
        args=list(setup(actor='0:5'))
        args[4]['actions']['14']['end_hexes']=[7]
        next(v for v in args[4]['stacks'] if v['id']=='1:1')['hexes']=[8]
        q=p.choose(*args)
        self.assertEqual(q['reason'],'tempo_secondary_late_threat__guard_hold')
        for v in args[4]['stacks']:
            if v['id'].startswith('1:'):v['stats'][-1]='WR'
        q=p.choose(*args)
        self.assertEqual(q['reason'],'tempo_shooter_raid')
        self.assertIn('0:5',p.pending)
    def test_risk_envelope(self):
        from ranged001_policy import stack_map
        args=setup()
        s=stack_map(args[4]);d=args[5]
        q=risk([0],'0:6',s,d)
        self.assertNotIn('1:1',q['slower'])
        self.assertIn('1:6',q['fast'])
    def test_tempo_dynamic_roles(self):
        p=TempoStrategy('team',0)
        p.choose(*setup())
        args=list(setup(actor='0:5',round=2))
        args[4]['stacks']=[v for v in args[4]['stacks'] if v['id']!='0:6']
        q=p.choose(*args)
        self.assertEqual(q['tempo']['roles'],['0:5'])
        self.assertEqual(q['reason'],'tempo_wait')
if __name__=='__main__':unittest.main()
