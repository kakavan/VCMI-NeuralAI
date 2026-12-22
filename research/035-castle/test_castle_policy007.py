import unittest
import numpy as np
from castle_policy007 import decision, validate_decision
from castle_tactics007 import NAMES, INDEX

class Tests(unittest.TestCase):
    def test_guard_and_recompute(self):
        row={'side':0,'local_step':1,'round':18,'values':[500,500],'legal_ids':[1,2,3],
             'action_types':{'1':0,'2':2,'3':3},'tactical':np.zeros((3,len(NAMES)),np.float32).tolist()}
        z=np.zeros((3,10),np.float32);z[0,8]=1
        a,e,g,h=decision(row,[],380001,z)
        self.assertEqual((a,g,h),(3,True,None))
        row.update(model_sha256='test',forecast=z.tolist(),policy_choice=a,explore=e,inactivity_guard=g,tactic_guide=h,chosen=a)
        validate_decision(row,[],380001,'test')
        row['chosen']=1
        with self.assertRaises(ValueError):validate_decision(row,[],380001,'test')
        validate_decision(row,[],380001,'test',forced=1)
    def test_guided(self):
        row={'side':0,'local_step':1,'round':1,'values':[500,500],'legal_ids':[1,2,3],
             'action_types':{'1':0,'2':2,'3':2},'tactical':np.zeros((3,len(NAMES)),np.float32).tolist()}
        row['tactical'][2][INDEX['shooter_cover_gain']]=1
        z=np.zeros((3,10),np.float32)
        found=False
        for seed in range(380001,380501):
            a,e,g,h=decision(row,[],seed,z)
            if h=='shooter_cover':
                self.assertEqual((a,e,g),(3,True,False));found=True;break
        self.assertTrue(found)

if __name__=='__main__':unittest.main()
