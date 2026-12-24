import unittest
from terminalrewind049 import continuation
class Tests(unittest.TestCase):
    def fixture(self):
        # Original known 15 opening AI steps, then 15 later requests.
        ai={2,4,6,8,10,12,14,18,20,22,24,26,28,30,33,*range(35,64,2)}
        self.assertEqual(len(ai),30)
        rows=[];steps=[]
        for i in range(1,73):
            actor=1 if i==9 else 6
            kind=8
            targets=['35','19'] if i==9 else ['10','11']
            side=int(i in ai)
            steps.append(dict(step=i,actor=actor,side=side,native_type=kind,targets=targets))
            rows.append(f"ACTION stackNumber '{actor}', actionType '8' target {{{','.join(targets)},}}")
        return dict(steps=steps),('\n'.join(rows)+'\n').encode()
    def test_schedule(self):
        plan,raw=self.fixture()
        events,prior,after,moves=continuation(plan,raw)
        self.assertEqual(len(events),97)
        self.assertEqual(len(prior),15)
        self.assertEqual(len(after),26)
        self.assertEqual(after[0][2],34)
        self.assertEqual(after[-1][0],30)
        self.assertEqual(len(moves.splitlines()),55)
        self.assertEqual(events[33],events[8])
    def test_reject_incomplete(self):
        plan,raw=self.fixture()
        with self.assertRaises(ValueError):continuation(plan,b'')
if __name__=='__main__':unittest.main()
