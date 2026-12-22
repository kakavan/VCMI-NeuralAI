import json
import unittest
from night032 import scenario,MODES,SEED_START,patch_objects,cells,allowed_modes,choose_mode,select_root

class Tests(unittest.TestCase):
    def test_scenarios(self):
        for mode in MODES:
            for seed in range(SEED_START,SEED_START+80):
                s=scenario(mode,seed)
                for army in s["armies"].values():
                    self.assertEqual(len(army),7)
                    self.assertGreaterEqual(sum(bool(x) for x in army),2)
                    self.assertTrue(all(x["amount"]>=2 for x in army if x))
                self.assertEqual(s["mirror"],mode in ("movement","mirror","shoot"))
                if s["mirror"]:self.assertEqual(s["armies"]["red"],s["armies"]["blue"])
    def test_patch(self):
        src={f"hero_{i}":{"type":"hero","options":{"owner":"red" if i%2==0 else "blue","type":f"ml:hero_{i}","army":[{}]*7,"experience":10,"primarySkills":{},"secondarySkills":[1],"spellBook":["preset","x"]}} for i in range(4)}
        original=json.dumps(src,sort_keys=True)
        dst=patch_objects(src,scenario("mirror",SEED_START))
        self.assertEqual(json.dumps(src,sort_keys=True),original)
        for obj in dst.values():
            self.assertEqual(obj["options"]["spellBook"],["preset"])
            self.assertEqual(obj["options"]["primarySkills"]["attack"],0)
        self.assertEqual(dst["hero_0"]["options"]["army"],dst["hero_1"]["options"]["army"])
    def test_render(self):
        def row(xs):return "".join(f"{x:>5}" for x in xs)+" "
        line="Speed |"+row([4,7]+[""]*8)+"|"+row([6,3]+[""]*8)+"|"
        self.assertEqual(cells(line,"Speed")[0][:2],[4,7])
        with self.assertRaises(ValueError):cells(line.replace("Speed","Other"),"Speed")
    def test_schedule(self):
        counts={m:{"batches":0} for m in MODES}
        for _ in range(20):
            m=choose_mode(counts,None);counts[m]["batches"]+=1
        self.assertEqual([counts[m]["batches"] for m in MODES],[5,5,4,3,3])
    def test_root(self):
        row={"step":1,"action_types":{"1":0,"2":2,"3":2},"legal_ids":[1,2,3]}
        rows=[{}, {},row,{},{}]
        self.assertEqual(select_root(rows,"movement",SEED_START,None),row)
        self.assertIsNone(select_root(rows,"shoot",SEED_START,None))
if __name__=="__main__":unittest.main()
