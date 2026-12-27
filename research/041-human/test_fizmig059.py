#!/usr/bin/env python3
import unittest
from fizmig059_queue import predict,contract
COLS=['Qty','HP left','HP','Speed','Attack','Defense','Dmg (min)','Dmg (max)','Shots','Queue','State']
def unit(k,speed,q,state='WAR'):
    return dict(id=k,creature='halberdier',hexes=[0],can_retaliate=True,unlimited_retaliation=False,stats=[10,10,10,speed,10,10,2,3,0,q,state])
def c(stacks,k=0):
    return dict(actor=stacks[0]['id'],round=2,stack_columns=COLS,stacks=stacks,action=dict(type=k))
class Tests(unittest.TestCase):
    def test_wait_normal(self):
        x=c([unit('0:6',18,0),unit('1:5',9,1),unit('1:0',5,2,'AR')])
        self.assertEqual(predict(x),dict(scope='wait_normal_remaining',actors=['1:5'],round=2))
    def test_wait_boundary_immediate(self):
        x=c([unit('0:0',5,0),unit('1:6',18,1,'AR')])
        self.assertEqual(predict(x),dict(scope='wait_phase_boundary',actors=['0:0'],round=2))
    def test_wait_boundary_tie(self):
        x=c([unit('0:1',6,0),unit('1:1',6,1,'AR')])
        self.assertEqual(predict(x)['actors'],['0:1','1:1'])
    def test_next_round(self):
        x=c([unit('0:0',5,0,'AR'),unit('0:6',18,2,'WR'),unit('1:6',18,1,'WR')],1)
        self.assertEqual(predict(x),dict(scope='next_round',actors=['1:6'],round=3))
    def test_nonattack_same(self):
        x=c([unit('0:0',5,0,'AR'),unit('1:6',18,1,'AR')],2)
        self.assertEqual(predict(x),dict(scope='nonattack_same',actors=['1:6'],round=2))
    def test_bad_order(self):
        x=c([unit('0:0',5,0),unit('1:6',18,1)])
        self.assertFalse(contract(x));self.assertEqual(predict(x)['scope'],'queue_contract_mismatch')
if __name__=='__main__':unittest.main()
