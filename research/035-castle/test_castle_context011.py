import unittest
from castle_context011 import decode_board,scene,retrieve


def fixture():
    names=['halberdier','marksman','royalGriffin','crusader','zealot','champion','archangel']
    def cell(i):
        if i==0:return '\x1b[31m\x1b[107m\x1b[7m6\x1b[0m'
        if i in (15,16):return '\x1b[34m5'+('↞' if i==15 else '')+'\x1b[0m'
        return '\x1b[90m◌\x1b[0m'
    rows=['\x1b[90m▏\x1b[0m'.join(cell(i) for i in range(y*15,y*15+15)) for y in range(11)]
    from castle_context011 import FIELDS
    slots={k:[['']*7,['']*7] for k in FIELDS}
    for k in FIELDS:
        slots[k][0][6]=slots[k][1][5]='WAR' if k=='State' else 5
    u=[[0]*35,[0]*35];u[0][3]=1;u[1][4]=1
    g={'nodes':{'Unit':u},'active_action_ids':[4,8],'edges':{}}
    def e(k,a,b,v):g['edges'][str(k)]={'index':[a,b],'attrs':v}
    e(('Unit','Occupies','Hex'),[0,1,1],[0,15,16],[[],[],[]])
    e(('Action','EndsAt','Hex'),[4],[1],[[]])
    e(('Unit','IsMeleedBy','Action'),[1],[4],[[0,1]])
    row=dict(side=0,legal_ids=[4,8],action_types={'4':3,'8':0},slots=slots)
    return g,row,rows,names


class Tests(unittest.TestCase):
    def test_exact_join(self):
        g,row,rows,names=fixture();s=scene(g,row,rows,names,{4,8})
        self.assertEqual(s['actor'],'0:6');self.assertEqual(s['actions']['4']['target'],'1:5');self.assertEqual(s['actions']['4']['end_hexes'],[1]);self.assertEqual(s['stacks'][1]['hexes'],[15,16])
        bad=rows.copy();bad[1]=bad[1].replace('34m5','31m5')
        with self.assertRaises(ValueError):scene(g,row,bad,names,{4,8})
        with self.assertRaises(ValueError):decode_board(rows[:10])
    def test_memory(self):
        r=[dict(root='a',turn=1,seed=1,vs_chosen='worse',vs_best='worse'),dict(root='b',turn=2,seed=2,vs_chosen='better',vs_best='worse')]
        m=retrieve(r,'a',2,1);self.assertEqual(m['examples'],r[:1]);self.assertEqual(m['vs_best'],{'worse':2})

if __name__=='__main__':unittest.main()
