#!/usr/bin/env python3
import unittest
from fizmig058_sequence import predict
COLS=['Qty','HP left','HP','Speed','Attack','Defense','Dmg (min)','Dmg (max)','Shots','Queue','State']
def unit(k,creature,q,h,lo,hi,ret=True,unlimited=False):
    return dict(id=k,creature=creature,hexes=[0],can_retaliate=ret,unlimited_retaliation=unlimited,
                stats=[q,h,h,5,10,10,lo,hi,0,0,'WAR'])
def run(x,y):
    return predict(dict(action=dict(type=3,actor='0:3',target='1:0'),stack_columns=COLS,stacks=[x,y]))['branches']
class Tests(unittest.TestCase):
    def test_double_counter(self):
        x=unit('0:3','crusader',3,10,2,2);y=unit('1:0','halberdier',3,10,2,2)
        self.assertEqual(run(x,y),[dict(sequence='DCD',actor_hp=[24,24],target_hp=[18,18])])
    def test_lethal_first(self):
        x=unit('0:3','crusader',3,10,10,10);y=unit('1:0','halberdier',1,10,2,2)
        self.assertEqual(run(x,y),[dict(sequence='D',actor_hp=[30,30],target_hp=[0,0])])
    def test_counter_death(self):
        x=unit('0:3','crusader',1,10,2,2);y=unit('1:0','halberdier',3,10,5,5)
        self.assertEqual(run(x,y),[dict(sequence='DC',actor_hp=[0,0],target_hp=[28,28])])
    def test_spent(self):
        x=unit('0:3','crusader',1,10,2,2);y=unit('1:0','halberdier',3,10,5,5,False)
        self.assertEqual(run(x,y),[dict(sequence='DD',actor_hp=[10,10],target_hp=[26,26])])
        y['unlimited_retaliation']=True
        self.assertEqual(run(x,y)[0]['sequence'],'DC')
    def test_survival_branches(self):
        x=unit('0:3','crusader',1,10,5,15);y=unit('1:0','halberdier',1,10,1,1)
        self.assertEqual({r['sequence'] for r in run(x,y)},{'D','DCD'})
if __name__=='__main__':unittest.main()
