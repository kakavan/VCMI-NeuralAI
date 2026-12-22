import tempfile
import unittest
from pathlib import Path
import numpy as np
from castle_team005 import labels,train,forecasts,save,load,select
from castle_policy005 import decision,validate_decision

class Tests(unittest.TestCase):
    def test_labels(self):
        a=labels({'interval_loss_pct':{'1':[10,20],'3':[20,30],'5':[30,40]},'terminal_loss_pct':[90,100]})
        np.testing.assert_allclose(a,[.3,.2,.2,.1,.1,.3,.2,.2,1,.9])
    def test_fit_and_restore(self):
        r=np.random.default_rng(42);x=r.random((96,24),dtype=np.float32);y=r.random((96,10),dtype=np.float32)
        g=[f'{i:08x}'+'0'*56 for i in range(len(x))];m,info=train(x,y,g,5)
        self.assertEqual((info['expert_examples'],info['coordinator_examples']),(72,24))
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'weights.json';save(p,m)
            self.assertTrue(np.array_equal(forecasts(x,m),forecasts(x,load(p))))
    def test_decision(self):
        ids=[1,2,3];kind={1:0,2:2,3:3};z=np.zeros((3,10),np.float32);z[0,8]=1
        row={'legal_ids':ids,'action_types':{str(k):v for k,v in kind.items()},'side':0,'local_step':1,'values':[500,500]}
        seed=next(s for s in range(1,100) if select(ids,kind,z,s,0,1)==(1,False))
        a,e,g=decision(row,[{'values':[500,500]}]*12,seed,z)
        self.assertEqual((a,e,g),(3,False,True))
        row.update(model_sha256='sha',forecast=z.tolist(),policy_choice=a,explore=e,inactivity_guard=g,chosen=a)
        validate_decision(row,[{'values':[500,500]}]*12,seed,'sha')
        row['chosen']=1
        with self.assertRaises(ValueError):validate_decision(row,[{'values':[500,500]}]*12,seed,'sha')
        validate_decision(row,[{'values':[500,500]}]*12,seed,'sha',forced=1)

if __name__=='__main__':unittest.main()
