import gzip, hashlib, json, tempfile, unittest
from pathlib import Path
import night031 as n
from night_policy031 import history
from night_quarantine029 import systemic, Unrepeatable

class Checks(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.p=Path(tmp.name)
        self.c={m:dict(batches=1) for m in n.MODES}
        self.c["retaliation"]["batches"]=0
        self.lanes=[dict(seed=i,runs=[i],status=s) for i,s in enumerate(("PASS","quarantined","quarantined","PASS"))]
        for x in self.lanes:
            (self.p/f"seed-{x['seed']}").mkdir()

    def test_dec22(self):
        status=n.classification(self.lanes,False,True,systemic(2,4))
        self.assertEqual(status,"ISOLATED")
        self.assertEqual(n.separate(self.p,self.lanes,status),[])
        self.assertFalse(list(self.p.glob("seed-*")))
        self.assertEqual(len(list((self.p/"isolated").iterdir())),4)

    def test_single(self):
        lanes=self.lanes[:2]
        status=n.classification(lanes,False,True,systemic(1,2))
        self.assertEqual(status,"PASS")
        self.assertEqual(n.separate(self.p,lanes,status),[0])
        self.assertTrue((self.p/"isolated/seed-1").exists())

    def test_fatal(self):
        for a,b in [(True,True),(False,False)]:
            self.assertEqual(n.classification(self.lanes,a,b,True),"FAILED")
        for status in ("failed","unexpected"):
            self.assertEqual(n.classification([dict(status=status)],False,True,True),"FAILED")
        self.assertEqual(n.classification([dict(status="partial")],False,True,True),"STOPPED")

    def test_schedule(self):
        options=n.available(self.c,{"retaliation"})
        self.assertNotIn("retaliation",options)
        self.assertEqual(n.select(options,"retaliation"),"shoot")
        self.assertEqual(n.select(options,"early"),"early")
        self.assertEqual(n.available(self.c,set(n.MODES)-{"guard"}),())
        self.assertEqual(n.select((),None),None)

    def test_retry(self):
        tags=[]
        self.assertEqual(n.retry_once(tags.append,"x",{},Unrepeatable),("matched_on_retry",None))
        self.assertEqual(tags,["retry-x"])
        def mismatch(tag):raise Unrepeatable({"a":1})
        self.assertEqual(n.retry_once(mismatch,"x",{"a":1},Unrepeatable)[0],"same_mismatch")
        self.assertEqual(n.retry_once(mismatch,"x",{},Unrepeatable)[0],"different_mismatch")
        with self.assertRaises(ZeroDivisionError):n.retry_once(lambda t:1/0,"x",{},Unrepeatable)

    def test_restart(self):
        for i,(exp,status) in enumerate([("NIGHT030","PASS"),("NIGHT031","PASS"),("NIGHT031","ISOLATED")]):
            path=self.p/"s"/f"batch-{i}"
            path.mkdir(parents=True)
            facts=dict(mode="retaliation",status=status,complete_roots=1,selected_roots=4,
                       quarantined_roots=2 if i==2 else 0,systemic_failure=i==2,
                       battles=7,action_types={},lanes=[])
            (path/"report.json").write_text(json.dumps(dict(experiment=exp,facts=facts)))
        stats,h=n.previous(self.p)
        self.assertEqual(h,{"retaliation"})
        self.assertEqual(stats["retaliation"]["quarantined"],2)
        self.assertEqual(history(self.p)[1]["retaliation"]["battles"],14)

    def test_frame(self):
        d=dict(category="prefix_transition_mismatch",step=3)
        for folder,key,x in [("baseline","expected",1),("a2","actual",2)]:
            p=self.p/folder/"battle"
            p.mkdir(parents=True)
            raw=json.dumps({"nodes":{"A":[x]}}).encode()
            with gzip.open(p/"observations.jsonl.gz","wb") as f:f.write(b"{}\n"*3+raw+b"\n")
            d[key]=dict(sha256=hashlib.sha256(raw).hexdigest())
        self.assertEqual(n.compare(self.p,self.p/"a2",d)["sample"],[["$.nodes.A[0]","1","2"]])
        d["actual"]["sha256"]="bad"
        with self.assertRaises(ValueError):n.compare(self.p,self.p/"a2",d)

if __name__=="__main__":unittest.main()
