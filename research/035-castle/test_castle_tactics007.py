import unittest
import numpy as np
from castle_tactics007 import tactics, INDEX, choose_progress

class Tests(unittest.TestCase):
    def test_features(self):
        u=np.zeros((3,35));u[:,0]=[.2,.3,.5];u[0,3]=1;u[1,1]=.5;u[2,4]=1
        g={'nodes':{'Unit':u.tolist()},'active_action_ids':[1,2,3], 'edges':{}}
        def e(k,a,b,v):g['edges'][str(k)]={'index':[a,b],'attrs':v}
        e(('Hex','Adjacent','Hex'),list(range(164)),list(range(1,165)),[[]]*164)
        e(('Unit','Occupies','Hex'),[0,1,2],[5,7,12],[[]]*3)
        e(('Action','EndsAt','Hex'),[1,2],[6,9],[[],[]])
        row={'side':0,'legal_ids':[1,2,3],'action_types':{'1':2,'2':2,'3':0},'slots':{'Qty':[[10,1,0,0,0,0,0],[5]*7]}}
        z=tactics(g,row)
        self.assertGreater(z[1,INDEX['closing_distance']],z[0,INDEX['closing_distance']])
        self.assertGreater(z[0,INDEX['shooter_cover_gain']],z[1,INDEX['shooter_cover_gain']])
        self.assertEqual(z[0,INDEX['friendly_singleton_present']],1)
        self.assertEqual(choose_progress([1,2,3],{1:2,2:2,3:0},z,np.zeros((3,10))),2)
        self.assertEqual(choose_progress([1,2,3],{1:2,2:2,3:3},z,np.zeros((3,10))),3)

if __name__=='__main__':unittest.main()
