#!/usr/bin/env python3
import unittest
from snapshot061_state import pack_state,restore_state,select_roots
from sfguard002_policy import Unified
from ranged005_pair import memory
class Tests(unittest.TestCase):
    def test_roundtrip(self):
        names=['safe','safe'];enabled=[True,True];u=Unified(names,enabled)
        u.plans={'0':dict(round=3,target='1:3',assignment=[dict(actor='0:2',hexes=[3,4])]),
                 '1':dict(round=3,target='0:0',assignment=[dict(actor='1:2',hexes=[5,6])])}
        n=dict(step=12,history_count=11,side=1,actor='1:2',round=3,serial=6,request_sha256='request',
            graph_sha256='graph',memory_before=memory(u.p),plan_before=u.plans)
        v=pack_state(names,enabled,n);r=restore_state(v)
        self.assertEqual(memory(r.p),memory(u.p));self.assertEqual(r.plans,u.plans)
        r.plans['0']['target']='changed';self.assertEqual(v['plan_memory']['0']['target'],'1:3')
        del v['plan_memory']['1']
        with self.assertRaises(ValueError):restore_state(v)
    def test_selection(self):
        sources={}
        for i in range(6):
            ns=[]
            for j in range(14):
                s=j%2;plans={'0':None,'1':None}
                if 6<=j<10:plans[str(s)]={'round':3}
                ns.append(dict(step=j+1,side=s,round=1 if j<6 else 3,actor=f'{s}:1',
                    request_sha256=f'r{i}-{j}',graph_sha256=f'g{i}-{j}',plan_before=plans,
                    action=dict(type=4 if j<6 else 3)))
            sources[f'source-{i}']=ns
        r=select_roots(sources);self.assertEqual(len(r),12)
        self.assertEqual(len({x['graph_sha256'] for x in r}),12)
        self.assertGreaterEqual(len({x['source'] for x in r}),3)
        for k in ('early_shot','active_plan','no_plan'):
            for s in (0,1):self.assertEqual(sum(x['category']==k and x['side']==s for x in r),2)
        with self.assertRaises(ValueError):select_roots({})
if __name__=='__main__':unittest.main()
