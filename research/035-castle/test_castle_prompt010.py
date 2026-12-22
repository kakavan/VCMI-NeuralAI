import json
import unittest
from castle_prompt010 import compact,payload_for,MAX_TOKENS,TIMEOUT

class Tests(unittest.TestCase):
    def test_compact(self):
        fields=('Qty','HP left','HP','Speed','Attack','Defense','Dmg (min)','Dmg (max)','Shots','Queue','State')
        slots={k:[[1]*7+['']*3,[2]*7+['']*3] for k in fields}
        p=dict(side=1,round=2,values=[500,480],slots=slots,tested=[dict(action_type=3,terminal_loss_pct=[90,100],interval_loss_pct={'1':[1,2],'3':[3,4],'5':[5,6]})],candidates=[dict(id=9,type=2,tactics=[.12345],forecast=list(range(10)))])
        m=dict(knowledge={'levels':[{'upgrade':str(i)} for i in range(7)],'unused':'x'*10000},tactical_columns=['x'],teams={'A':[p],'B':[]})
        c=compact(m)
        self.assertEqual(c['teams']['A'][0]['candidates'],[[9,2,[.123],[8,9]]])
        self.assertEqual(c['teams']['A'][0]['stacks'][1][0],[2]*11)
        self.assertEqual(c['teams']['A'][0]['tested'][0],[3,[90,100],[[1,2],[3,4],[5,6]]])
        self.assertEqual(c['teams']['B'],[])
        req=payload_for(m,'castle-qwen')
        self.assertEqual(json.loads(req['messages'][1]['content']),c)
        self.assertLess(len(req['messages'][1]['content']),len(json.dumps(m)))
        self.assertFalse(req['chat_template_kwargs']['enable_thinking'])
        self.assertEqual(req['max_tokens'],1024)
        self.assertEqual(TIMEOUT,600)

if __name__=='__main__':unittest.main()
