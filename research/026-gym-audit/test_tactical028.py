import unittest
from tactical_policy028 import choose, features

def example():
    return {"nodes":{"Unit":[[],[],[]]},"edges":{
        str(("Action","By","Unit")):{"index":[[10,11,12],[0,0,0]],"attrs":[[],[],[]]},
        str(("Player","Owns","Unit")):{"index":[[0,1,1],[0,1,2]],"attrs":[[],[],[]]},
        str(("Unit","IsMeleedBy","Action")):{"index":[[1,2],[10,11]],"attrs":[[0,1],[0,1]]},
        str(("Unit","IsShotBy","Action")):{"index":[[],[]],"attrs":[]},
        str(("Unit","MeleeDmg","Unit")):{"index":[[0,0],[1,2]],"attrs":[[-.5,-.1,-.8,-.4,-.1],[0,0,-1,-.1,.1]]},
        str(("Unit","ShootDmg","Unit")):{"index":[[],[]],"attrs":[]}}}

class Tests(unittest.TestCase):
    def test_scoring(self):
        obs=example();ids=[10,11,12];k={10:3,11:3,12:2}
        self.assertEqual(choose(obs,ids,k,"maximum_damage",1,1),10)
        self.assertEqual(choose(obs,ids,k,"kill_priority",1,1),11)
        self.assertEqual(choose(obs,ids,k,"retaliation_aware",1,1),11)
    def test_fallback(self):
        self.assertEqual(choose({},[12],{12:2},"maximum_damage",1,1),12)
    def test_primary(self):
        obs=example()
        e=obs["edges"][str(("Unit","IsMeleedBy","Action"))]
        e["index"][0].append(2);e["index"][1].append(10);e["attrs"].append([1,0])
        self.assertEqual(features(obs,[10],{10:3})[10]["target"],1)
        e["attrs"][-1]=[0,1]
        with self.assertRaises(ValueError): features(obs,[10],{10:3})
    def test_bad_damage(self):
        obs=example()
        obs["edges"][str(("Unit","MeleeDmg","Unit"))]["attrs"][0][2]=1.5
        with self.assertRaises(ValueError): features(obs,[10],{10:3})

    def test_signed_health_gain(self):
        obs=example()
        data=obs["edges"][str(("Unit","MeleeDmg","Unit"))]["attrs"]
        data[0]=[.5,.1,-.8,-.4,.2]
        data[1]=[-.2,-.1,.3,.1,-.1]
        f=features(obs,[10,11],{10:3,11:3})
        self.assertEqual(f[10]["attacker_self_hp"],-500)
        self.assertEqual(f[11]["defender_self_hp"],-300)
        self.assertEqual(choose(obs,[10,11],{10:3,11:3},"maximum_damage",1,1),10)
        self.assertEqual(choose(obs,[10,11],{10:3,11:3},"retaliation_aware",1,1),10)
        from opening_policy027 import choose as old
        self.assertEqual(choose(obs,[10,11],{10:3,11:3},"attack_first",1,1),old([10,11],{10:3,11:3},"attack_first",1,1))

    def test_nonfinite_and_nonquantized(self):
        for bad in (float("nan"),float("inf"),.12345):
            obs=example()
            obs["edges"][str(("Unit","MeleeDmg","Unit"))]["attrs"][0][0]=bad
            with self.assertRaises(ValueError): features(obs,[10],{10:3})

if __name__=="__main__":
    unittest.main()
