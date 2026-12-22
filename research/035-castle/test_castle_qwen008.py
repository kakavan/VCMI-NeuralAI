import unittest
from castle_qwen008 import validate_reply

class Tests(unittest.TestCase):
    def test_strict_menu(self):
        menu={'teams':{'A':[{'seed':390001,'turn':3,'root_sha256':'a','candidates':[{'id':1,'action':42}]}],'B':[]}}
        reply={'A':{'id':1,'reason':'test cover'},'B':None}
        self.assertEqual(validate_reply(reply,menu)[0]['action'],42)
        for bad in (True,42,2,'1'):
            with self.assertRaises(ValueError):validate_reply({'A':{'id':bad,'reason':'x'},'B':None},menu)
        with self.assertRaises(ValueError):validate_reply({'A':None,'B':None},menu)
        with self.assertRaises(ValueError):validate_reply({**reply,'C':None},menu)

if __name__=='__main__':unittest.main()
