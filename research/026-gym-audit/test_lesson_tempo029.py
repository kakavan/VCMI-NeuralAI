import unittest
from lesson_tempo029 import snapshot, examine

def fixture(active=2):
    def row(name,left,right):
        def block(values,side):
            out=""
            for i,v in enumerate(values):
                s=f"{v:>5}"
                if i==active and side==0:
                    s="\x1b[31m\x1b[107m\x1b[7m"+s+"\x1b[0m"
                out+=s
            return out
        return f"{name:>16} |{block(left,0)} |{block(right,1)} |"
    l=[40,59,1]+[""]*7
    r=[25]+[""]*9
    return "\n".join([row("Qty",l,r),
                     row("Stack #",[0,1,2]+[""]*7,[0]+[""]*9),
                     row("State",["WAR","WAR","WAR"]+[""]*7,["WAR"]+[""]*9),
                     row("Shots",[24,0,0]+[""]*7,[0]+[""]*9),
                     row("Queue",[2,3,1]+[""]*7,[4]+[""]*9)])
class Tests(unittest.TestCase):
    def test_snapshot(self):
        s=snapshot(fixture())
        self.assertEqual(s["active_slot"],2)
        self.assertEqual(s["qty"][0][:3],[40,59,1])
        self.assertEqual(s["state"][1][0],"WAR")
    def test_candidate(self):
        d={"step":1,"sha256":"test","legal_ids":[10,11],"action_types":{"10":3,"11":0},"chosen":11}
        z=examine([d],[snapshot(fixture())])
        self.assertEqual(z["retaliation_opportunity_count"],1)
        self.assertEqual(z["retaliation_opportunities"][0]["legal_melee_actions"],[10])
        self.assertEqual(z["shooter_actions"],0)
    def test_shoot(self):
        d={"step":1,"sha256":"test","legal_ids":[10],"action_types":{"10":4},"chosen":10}
        z=examine([d],[snapshot(fixture(0))])
        self.assertEqual(z["shooter_actions"],1)
        self.assertIsNone(z["first_observed_shooter_absent_step"])
if __name__=="__main__":
    unittest.main()
