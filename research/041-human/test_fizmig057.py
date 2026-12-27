#!/usr/bin/env python3
import unittest
from fizmig057_damage import *
class Tests(unittest.TestCase):
    def unit(self,q=10,attack=10,defense=10,lo=2,hi=3,top=10):
        return {'Qty':q,'HP':10,'HP left':top,'Attack':attack,'Defense':defense,'Dmg (min)':lo,'Dmg (max)':hi}
    def test_formula(self):
        for d,num in ((-29,60),(-28,60),(-1,195),(0,200),(1,210),(60,800),(61,800)):
            self.assertEqual(bounds(self.unit(attack=100+d),self.unit(defense=100))['multiplier_numerator'],num)
        self.assertEqual(bounds(self.unit(),self.unit())['raw'],[20,30])
        self.assertEqual(bounds(self.unit(q=11),self.unit())['raw'],[22,33])
    def test_clipping(self):
        x=bounds(self.unit(attack=60),self.unit(q=1,top=8))
        self.assertEqual(x['effective'],[8,8]);self.assertTrue(x['lethal_lower_bound'])
    def test_observed_binary64_rounding(self):
        for q,actual,rational in ((2,204,205),(4,409,410)):
            x=bounds(self.unit(q=q,attack=30,lo=50,hi=50),self.unit(q=100,defense=9))
            self.assertEqual(x['raw'],[actual,actual])
            self.assertEqual(x['mathematical_raw'],[rational,rational])
    def test_rounding(self):
        x=bounds(self.unit(q=1,lo=1,hi=1,attack=0),self.unit(defense=60))
        self.assertEqual(x['raw'],[1,1])
    def test_native_groups(self):
        units=' | '.join(f'{n}:{n//7}:core:halberdier:1@1' for n in range(14))
        s="ACTION {BattleAction: side '0', stackNumber '0', actionType '8', actionSubtype '-1', target {1,2,}} valid=1 | "+units+"\nHIT 0 target=7 counter=0 ranged=0\nHIT 7 target=0 counter=1 ranged=0\n"
        x=groups(s);self.assertEqual(x[0]['hits'][1]['counter'],1);self.assertEqual(x[0]['hits'][0]['target'],'1:0')
        with self.assertRaises(ValueError):groups(s.replace('valid=1','valid=0'))
    def fixture(self,after_top=5,double=False):
        def unit(n,top=10):
            return dict(id=unit_id(n),creature='halberdier',hexes=[n],can_retaliate=True,unlimited_retaliation=False,
                        stats=[1,top,10,5,6,6,2,5,0,0,'WAR'])
        def cap(step,actor,kind,ss,target=None):
            c=dict(step=step,round=1,side=int(actor[0]),actor=actor,chosen=100+step,request_sha256=str(step),
                   action=dict(type=kind,actor=actor,target=target,end_hexes=[0] if kind==3 else []),
                   stack_columns=list(COLS),stacks=ss)
            c['prediction']=prediction(c);return c
        before=cap(1,'0:0',3,[unit(n) for n in range(14)],'1:0')
        after=cap(2,'1:0',1,[unit(n,after_top if n==7 else 10) for n in range(14)])
        units=' | '.join(f'{n}:{n//7}:core:halberdier:1@1' for n in range(14))
        s="ACTION {BattleAction: side '0', stackNumber '0', actionType '8', actionSubtype '-1', target {1,2,}} valid=1 | "+units+"\nHIT 0 target=7 counter=0 ranged=0\n"
        if double:s+="HIT 0 target=7 counter=0 ranged=0\n"
        s+="ACTION {BattleAction: side '1', stackNumber '7', actionType '7', actionSubtype '-1', target {}} valid=1 | "+units+"\n"
        return [before,after],s
    def test_isolated_hit(self):
        c,s=self.fixture()
        r=evaluate(c,s);self.assertEqual(r[0]['status'],'PASS');self.assertEqual(r[0]['actual_hp_loss'],5)
        self.assertEqual(summarize(r)['distinct_positions'],1)
        c,s=self.fixture(after_top=1)
        r=evaluate(c,s);self.assertEqual(r[0]['status'],'MISMATCH');self.assertEqual(summarize(r)['mismatches'],1)
    def test_excluded_double_hit(self):
        c,s=self.fixture(double=True)
        r=evaluate(c,s);self.assertEqual(r[0]['reason'],'multiple_or_nonprimary_direct_hits')
        self.assertEqual(summarize(r)['tested'],0)
if __name__=='__main__':unittest.main()
