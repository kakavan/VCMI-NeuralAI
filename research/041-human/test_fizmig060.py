#!/usr/bin/env python3
import unittest
from fizmig060_reach import predict,compare
COLS=['Qty','HP left','HP','Speed','Attack','Defense','Dmg (min)','Dmg (max)','Shots','Queue','State']
def unit(k,creature,hexes,speed):
    return dict(id=k,creature=creature,hexes=hexes,stats=[10,10,10,speed,10,10,2,3,0,0,'WAR'])
def c(actor,block,edges):
    return dict(actor=actor['id'],side=int(actor['id'][0]),step=1,request_sha256='fixture',stack_columns=COLS,stacks=[actor,block],adjacency=edges)
class Tests(unittest.TestCase):
    def setUp(self):
        self.edges=[[x,y] for x in range(15) for y in (x-1,x+1) if 0<=y<15]
    def test_ground_blocked(self):
        x=c(unit('0:0','halberdier',[0],5),unit('1:0','halberdier',[2],5),self.edges)
        p=predict(x,self.edges);self.assertEqual(p['move'],[[1]]);self.assertEqual(p['melee'],[['1:0',[1]]])
    def test_flyer_crosses_blocker(self):
        x=c(unit('0:2','royalGriffin',[0,1],5),unit('1:0','halberdier',[3],5),self.edges)
        p=predict(x,self.edges);self.assertIn([4,5],p['move']);self.assertNotIn([2,3],p['move'])
    def test_wide_ground(self):
        x=c(unit('1:5','champion',[7,8],5),unit('0:0','halberdier',[5],5),self.edges)
        p=predict(x,self.edges);self.assertIn([6,7],p['move']);self.assertNotIn([4,5],p['move']);self.assertIn(['0:0',[6,7]],p['melee'])
    def test_mismatch_preserved(self):
        x=c(unit('0:0','halberdier',[0],5),unit('1:0','halberdier',[2],5),self.edges)
        x['reach_prediction']=predict(x,self.edges);x['legal_menu']=[]
        r=compare(x);self.assertEqual(r['status'],'MISMATCH');self.assertEqual(r['extra_move'],[(1,)])
if __name__=='__main__':unittest.main()
