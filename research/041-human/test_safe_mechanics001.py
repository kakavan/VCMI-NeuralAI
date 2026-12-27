#!/usr/bin/env python3
import unittest
from collections import deque
from safe_mechanics001_guard import assess_guard
from safe_mechanics001_policy import Unified
from safe_mechanics001 import CELLS,OLD_CELLS,SEEDS,reason_counts,coverage_status
COLS=['Qty','HP left','HP','Speed','Attack','Defense','Dmg (min)','Dmg (max)','Shots','Queue','State']
def unit(k,creature,h,speed,queue,damage=2,shots=0,state='WAR',qty=10):
    return dict(id=k,creature=creature,hexes=[h],can_retaliate=False,unlimited_retaliation=False,
        stats=[qty,10,10,speed,10,10,damage,damage,shots,queue,state])
class Tests(unittest.TestCase):
    def setUp(self):
        # Synthetic graph with an articulation at the shared attack endpoint.
        adj=[set() for _ in range(165)]
        for i,j in [(i,i+1) for i in range(164)]+[(5,10)]:adj[i].add(j);adj[j].add(i)
        self.d=[]
        for i in range(165):
            q=deque([i]);dist={i:0}
            while q:
                x=q.popleft()
                for y in adj[x]:
                    if y not in dist:dist[y]=dist[x]+1;q.append(y)
            self.d.append([dist[j] for j in range(165)])
        self.facts=dict(actor='0:3',stack_columns=COLS,stacks=[
            unit('0:3','crusader',4,6,0,10),
            unit('1:2','royalGriffin',6,6,1,2),
            unit('1:3','crusader',10,6,3,2,state='AR'),
            unit('0:1','marksman',1,5,2,2,5)])
        self.facts['stacks'][1]['unlimited_retaliation']=True
        self.n=dict(type=3,actor='0:3',target='1:2',end_hexes=[5])
        self.p=dict(type=3,actor='0:3',target='1:3',end_hexes=[5])
    def test_coverage(self):
        self.assertEqual(coverage_status([dict(games_changed=0)]),'NO_TRIGGER')
        self.assertEqual(coverage_status([dict(games_changed=7),dict(games_changed=7)]),'INSUFFICIENT_COVERAGE')
        self.assertEqual(coverage_status([dict(games_changed=8)]),'COVERED_EXPLORATORY')
    def test_reasons(self):
        r=dict(mechanics_reasons={'0':{'natural_target_already_acted':2,'static_threat_upper_bound_reduction':1}},
               mechanics_checks={'0':3},mechanics_vetoes={'0':1})
        self.assertEqual(reason_counts([r,r],0),{'natural_target_already_acted':4,'static_threat_upper_bound_reduction':2})
        r['mechanics_checks']['0']=4
        with self.assertRaises(ValueError):reason_counts([r],0)
    def test_schedule(self):
        self.assertEqual(len(OLD_CELLS),23);self.assertEqual(len(CELLS)*len(SEEDS),736)
        self.assertEqual(Unified(('mech','team'),(True,False)).p.names,('ranged','team'))
    def test_fallbacks(self):
        n,p=self.n,self.p
        self.assertFalse(assess_guard(dict(round=1),self.facts,n,dict(p,end_hexes=[9]),self.d)['veto'])
        self.facts['stacks'][0]['creature']='champion'
        self.assertEqual(assess_guard(dict(round=1),self.facts,n,p,self.d)['reason'],'unsupported_natural_damage')
    def test_qualifying_case(self):
        r=assess_guard(dict(round=1),self.facts,self.n,self.p,self.d)
        self.assertTrue(r['veto'],r)
        self.assertEqual(r['max_remaining_qty'],0)
        self.facts['stacks'][1]['stats'][-1]='R'
        self.assertFalse(assess_guard(dict(round=1),self.facts,self.n,self.p,self.d)['veto'])
if __name__=='__main__':unittest.main()
