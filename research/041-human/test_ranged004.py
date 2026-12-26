#!/usr/bin/env python3
import unittest
from unittest import mock
from ranged004_pair import Pair,summarize,POLICIES
from ranged001_policy import Strategy
from ranged001_tempo import TempoStrategy
from test_ranged001 import setup

def mirrored(actor='1:6',**k):
    """The fixture, seen from a defender turn."""
    args=list(setup(**k));args[0]['side']=1
    args[4]['actor']=actor
    for v in args[4]['actions'].values():
        v['actor']=actor;v['target']='0:1' if v['target'] else None
    return args

class Test(unittest.TestCase):
    def test_base_pair_keeps_network_choice(self):
        p=Pair('base','base')
        for args in (setup(),mirrored()):
            q=p.choose(*args);self.assertEqual((q['chosen'],q['policy']),(14,'base'))
    def test_acting_side_matches_single_side_policy(self):
        for name,cls in (('raid',Strategy),('ranged',Strategy),('team',TempoStrategy)):
            alone=cls(name,0);pair=Pair(name,'base')
            for k in (dict(),dict(),dict(round=2,angel_hex=13)):
                a=alone.choose(*setup(**k));b=pair.choose(*setup(**k))
                self.assertEqual((a['chosen'],a['reason']),(b['chosen'],b['reason']))
    def test_memories_are_separate(self):
        p=Pair('raid','raid')
        q=p.choose(*setup());self.assertEqual(q['reason'],'raid_wait')
        self.assertEqual(q['memory']['0']['waited'],1);self.assertIsNone(q['memory']['1']['waited'])
        q=p.choose(*setup());self.assertTrue(q['memory']['0']['pending']);self.assertFalse(q['memory']['1']['pending'])
        q=p.choose(*mirrored());self.assertEqual(q['reason'],'raid_wait')
        self.assertTrue(q['memory']['0']['pending']);self.assertEqual(q['memory']['1']['side'],1)
    @mock.patch('ranged004_pair.dump',lambda v:{}) # the spies below are not serializable state
    def test_observer_remembers_played_move(self):
        p=Pair('team','base');seen=[]
        inner=p.sides[0].choose
        p.sides[0].choose=lambda *a:(seen.append(a[-1]),inner(*a))[1]
        args=mirrored();args[-1]=11
        p.choose(*args)
        self.assertEqual(seen,[11])
        p=Pair('team','ranged');seen=[]
        inner=p.sides[0].choose
        p.sides[0].choose=lambda *a:(seen.append(a[-1]),inner(*a))[1]
        q=p.choose(*mirrored(actor='1:1'))
        self.assertNotEqual(q['chosen'],14);self.assertEqual(seen,[q['chosen']])

def rows(seeds,change=lambda a,d,side:(0,0.,0.)):
    out=[]
    for a in POLICIES:
        for d in POLICIES:
            for s in seeds:
                m={}
                for side in (0,1):
                    w,e,o=change(a,d,side)
                    m[str(side)]=dict(win=1-side+w,enemy_loss=.5+e,own_loss=.5+o)
                out.append(dict(attacker=a,defender=d,seed=s,metrics=m))
    return out

class Summary(unittest.TestCase):
    def test_identical_is_not_worse(self):
        z=summarize(rows(range(4)),range(4),draws=50)
        self.assertEqual(len(z['cells']),16);self.assertEqual(len(z['tactics']),6)
        self.assertTrue(all(t['robust'] for t in z['tactics']))
    def test_one_counter_is_allowed_two_are_not(self):
        def hurt(bad):
            return lambda a,d,side:(0,0.,.1) if side==0 and a=='raid' and d in bad else (0,0.,0.)
        get=lambda z:next(t for t in z['tactics'] if t['side']==0 and t['tactic']=='raid')
        one=get(summarize(rows(range(4),hurt({'team'})),range(4),draws=50))
        self.assertTrue(one['robust']);self.assertEqual(one['versus'][3]['worse_seeds'],[0,1,2,3])
        self.assertFalse(get(summarize(rows(range(4),hurt({'team','raid'})),range(4),draws=50))['robust'])
    def test_three_lost_wins_reject(self):
        def change(a,d,side):
            return (-1,0.,0.) if side==0 and a=='raid' and d=='team' else (0,0.,0.)
        z=summarize(rows(range(3),change),range(3),draws=50)
        self.assertFalse(z['tactics'][0]['robust'])
    def test_missing_battle_gives_no_verdict(self):
        r=rows(range(3));r=[x for x in r if not (x['attacker']=='raid' and x['defender']=='base' and x['seed']==1)]
        z=summarize(r,range(3),draws=50)
        self.assertIsNone(z['tactics'][0]['robust']);self.assertEqual(z['tactics'][0]['versus'][0]['pairs'],2)

if __name__=='__main__':unittest.main()
