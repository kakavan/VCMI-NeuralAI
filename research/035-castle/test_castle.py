import unittest
from castle_common import scenario,validate_initial,validate_records,KNOWLEDGE,QUANTITIES
class TestCastle(unittest.TestCase):
    def row(self):
        slots={"Qty":[list(QUANTITIES)+[0]*3 for _ in range(2)]}
        for k in ("Attack","Defense","Shots","Dmg (min)","Dmg (max)","HP","HP left","Speed"):
            slots[k]=[[1]*7+[""]*3 for _ in range(2)]
        return dict(turn=1,side=0,local_step=1,legal_ids=[2,3],chosen=2,action_types={"2":2,"3":3},slots=slots,values=[500,500])
    def test_army(self):
        s=scenario()
        self.assertEqual(s["armies"]["red"],s["armies"]["blue"])
        self.assertEqual(sum(x["amount"] for x in s["armies"]["red"]),285)
        self.assertEqual(len(KNOWLEDGE["creatures"]),14)
    def test_initial(self):
        r=self.row();self.assertEqual(len(validate_initial(r)),7)
        r["slots"]["Speed"][1][0]=2
        with self.assertRaises(ValueError):validate_initial(r)
    def test_dual(self):
        a=self.row();b=dict(a,turn=2,side=1)
        ends={s:dict(steps=1,terminal=True,truncated=False,winner=0,values=[200,0]) for s in (0,1)}
        self.assertEqual(validate_records([a,b],ends)["loss_pct"],[60,100])
        with self.assertRaises(ValueError):validate_records([a],ends)
        b["chosen"]=8
        with self.assertRaises(ValueError):validate_records([a,b],ends)
if __name__=="__main__":unittest.main()
