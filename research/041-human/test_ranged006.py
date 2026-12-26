#!/usr/bin/env python3
import unittest
from test_ranged001 import setup
from ranged004_pair import Pair
from ranged005_pair import memory,force
from ranged006_policy import event,candidate,CONTEXTS,FACTORS,BITS
from ranged006_stats import summary
class Tests(unittest.TestCase):
    def test_event(self):
        n=dict(side=0,round=1,actor='0:6',reason='tempo_shooter_raid',action=dict(type=3))
        self.assertEqual(event(n,0),'raid')
        self.assertIsNone(event(n,1))
        n['round']=2;self.assertIsNone(event(n,0))
    def test_shot_and_raid(self):
        row,h,z,t,f,d,base=setup()
        f['actions']['15']['target']='1:6'
        note=dict(chosen=15)
        self.assertEqual(candidate('shot',CONTEXTS[0],note,row,f,z,t),15)
        f['actions']['15']['target']='1:1'
        self.assertIsNone(candidate('shot',CONTEXTS[0],note,row,f,z,t))
        self.assertIsNone(candidate('raid',CONTEXTS[0],dict(chosen=14),row,f,z,t))
        f['stacks'].append(dict(id='1:4',hexes=[23],stats=[20,30,30,12,7,9,'WAR']))
        f['actions']['16']=dict(type=3,actor='0:6',target='1:4',end_hexes=[12])
        row['legal_ids'].append(16);row['action_types']['16']=3;z.append([0.]*10);t.append([0.]*19)
        self.assertEqual(candidate('raid',CONTEXTS[0],dict(chosen=14),row,f,z,t),16)
    def test_cover(self):
        row,h,z,t,f,d,base=setup(actor='0:2')
        t=[list(v) for v in t];t[2][8]=1.;t[3][8]=2.
        self.assertEqual(candidate('cover',CONTEXTS[0],dict(chosen=10),row,f,z,t),13)
        self.assertEqual(candidate('cover',CONTEXTS[0],dict(chosen=13),row,f,z,t),10)
    def test_factorial(self):
        seeds=(1,2,3,4);rows=[]
        for a,d,s in CONTEXTS:
            for seed in seeds:
                for m in range(8):
                    c,sh,r=(bool(m&BITS[f]) for f in FACTORS)
                    own=.7-.02*c-.03*sh-.04*r-.05*c*sh
                    rows.append(dict(attacker=a,defender=d,focal_side=s,seed=seed,mask=m,pre_action_rng=str(seed),
                        metrics={str(s):dict(enemy_loss=.9,own_loss=own,win=1,own_shooter_remaining=.2)},
                        factors={f:dict(status='applied' if m&BITS[f] else 'disabled') for f in FACTORS}))
        out=summary(rows,seeds,draws=20)[0]
        self.assertAlmostEqual(out['cells'][7]['delta']['own_loss']['mean'],-14)
        eff=next(x for x in out['effects'] if x['factors']==['cover','shot'])
        self.assertAlmostEqual(eff['contrasts']['own_loss']['mean'],-5)
        eff=next(x for x in out['effects'] if x['degree']==3)
        self.assertAlmostEqual(eff['contrasts']['own_loss']['mean'],0)
        with self.assertRaises(ValueError):summary(rows[:-1],seeds,draws=20)
if __name__=='__main__':unittest.main()
