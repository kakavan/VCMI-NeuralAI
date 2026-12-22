import unittest
from castle_qwen011 import validate_reply,MAX_TOKENS

class Tests(unittest.TestCase):
    def test_exact_echo(self):
        facts={'type':3,'actor':'0:6','target':'1:1','end_hexes':[15]}
        p={'seed':390101,'turn':1,'root_sha256':'abc','candidates':[{'id':1,'action':7}],'scene':{'actions':{'7':facts}}}
        menu={'teams':{'A':[p],'B':[]}}
        reply={'A':{'id':1,'actor':'0:6','target':'1:1','end_hexes':[15],'reason':'test'},'B':None}
        self.assertEqual(validate_reply(reply,menu)[0]['facts'],facts)
        for k,bad in [('actor','0:1'),('target','1:2'),('end_hexes',[16]),('end_hexes',[True]),('id',True)]:
            v={**reply,'A':{**reply['A'],k:bad}}
            with self.assertRaises(ValueError):validate_reply(v,menu)
        self.assertEqual(MAX_TOKENS,24576)

if __name__=='__main__':unittest.main()
