import unittest
from guard_policy029 import distance, guard_scores, decide, TOTAL
from lesson_maps029 import armies, expected_quantities

def obs():
    e={}
    def add(key,pairs):
        e[str(key)]={"index":[[x for x,y in pairs],[y for x,y in pairs]],"attrs":[[] for _ in pairs]}
    add(("Action","By","Unit"),[(10,1),(11,1)])
    add(("Player","Owns","Unit"),[(0,0),(0,1),(1,2)])
    add(("Unit","Occupies","Hex"),[(0,0),(1,4),(2,3)])
    add(("Unit","ShootDmg","Unit"),[(0,2)])
    add(("Hex","Adjacent","Hex"),[(0,1),(1,2),(2,3),(2,4)])
    add(("Action","EndsAt","Hex"),[(10,4),(11,1)])
    return {"edges":e}

class Tests(unittest.TestCase):
    def test_distance(self):
        a={0:{1},1:{0,2},2:{1}}
        self.assertEqual(distance(a,2,{0},set()),2)
        self.assertEqual(distance(a,2,{0},{1}),4)
    def test_blocking(self):
        ids=[10,11,12]
        k={10:1,11:2,12:0}
        s=guard_scores(obs(),ids,k)
        self.assertGreater(s[11],s[10])
        self.assertEqual(s[10],s[12])
        for seed in range(10):
            a,used,_=decide(obs(),ids,k,"guard_approach",seed,1)
            self.assertTrue(used)
            self.assertEqual(a,11)
    def test_no_attack_override(self):
        self.assertEqual(guard_scores({},[10,11],{10:2,11:3}),{})
    def test_budget_and_armies(self):
        self.assertEqual(TOTAL,68)
        self.assertEqual(armies(3,25)["blue"][0]["amount"],25)
        self.assertEqual(expected_quantities(3,25)[1][0],25)
        self.assertEqual(expected_quantities(3)[1][0],50)
if __name__=="__main__":
    unittest.main()
