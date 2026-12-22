import hashlib
import unittest
from castle_bridge002 import validate_prediction,MODEL_SHA

class TestBridge(unittest.TestCase):
    def test_select(self):
        raw=b"graph";ids=[8,3,7]
        reply={"sha256":hashlib.sha256(raw).hexdigest(),"ids":ids,"scores":[[.5,.4,0,.5,.4,0],[.5,.2,0,.5,.2,0],[.1,0,0,.1,0,0]],"model_sha256":MODEL_SHA,"action":3}
        self.assertEqual(validate_prediction(raw,ids,reply),3)
        reply["action"]=8
        with self.assertRaises(ValueError):validate_prediction(raw,ids,reply)
        reply["action"]=3
        with self.assertRaises(ValueError):validate_prediction(b"other",ids,reply)
        reply["scores"][0][0]=float("nan")
        with self.assertRaises(ValueError):validate_prediction(raw,ids,reply)
if __name__=="__main__":unittest.main()
