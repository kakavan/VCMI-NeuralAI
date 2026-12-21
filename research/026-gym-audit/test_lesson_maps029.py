import copy
import unittest
from unittest.mock import patch
import json
from pathlib import Path
import tempfile
import zipfile
import lesson_maps029 as maps
from lesson_maps029 import armies, patch_objects, expected_quantities, render_quantities, SPLITS

class Tests(unittest.TestCase):
    def test_equal_composition(self):
        for n in SPLITS:
            a=armies(n)
            self.assertEqual(len(a["red"]),7)
            self.assertEqual(sum(s["amount"] for s in a["red"] if s.get("type")=="core:pikeman"),60)
            self.assertEqual(sum(s["amount"] for s in a["red"] if s.get("type")=="core:marksman"),40)
            self.assertEqual(sum(bool(x) for x in a["red"]),2+n)
            self.assertEqual(a["blue"][0]["amount"],50)
    def test_patch_only_army(self):
        old={f"hero_{i}":{"type":"hero","options":{"owner":"red" if i%2==0 else "blue","type":f"ml:hero_{i}","army":[{}]*7,"name":str(i)}} for i in range(4)}
        old["town_0"]={"type":"town"}
        before=copy.deepcopy(old)
        new=patch_objects(old,3)
        self.assertEqual(old,before)
        self.assertEqual(new["hero_2"]["options"]["army"],armies(3)["red"])
        for i in range(4):new[f"hero_{i}"]["options"]["army"]=old[f"hero_{i}"]["options"]["army"]
        self.assertEqual(new,old)
    def test_renderer(self):
        q=expected_quantities(3)
        row=lambda v:"".join(f"{n if n else '':>5}" for n in v)
        text=f"{'Qty':>16} |{row(q[0])} |{row(q[1])} |"
        self.assertEqual(render_quantities(text),q)
        with self.assertRaises(ValueError):render_quantities("bad")
    def test_zip_rewrite_regression(self):
        # The old implementation reused source ZipInfo and could corrupt
        # its reader's offsets/CRC when objects.json changed size.
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            src=root/"base.vmap"
            old={f"hero_{i}":{"type":"hero","options":{"owner":"red" if i%2==0 else "blue","type":f"ml:hero_{i}","army":[{}]*7}} for i in range(4)}
            payload={"header.json":json.dumps({"players":{"red":{},"blue":{}}}).encode(),
                     "objects.json":json.dumps(old,separators=(",",":")).encode(),
                     "surface_terrain.json":b'["unchanged terrain"]'}
            with zipfile.ZipFile(src,"w",compression=zipfile.ZIP_DEFLATED) as z:
                for k,v in payload.items():z.writestr(k,v)
            before=src.read_bytes()
            with patch.object(maps,"BASE_SHA",maps.digest(src)):
                for n in SPLITS:
                    dst=root/f"split-{n}.vmap"
                    meta=maps.make_map(src,dst,n)
                    self.assertEqual(meta["sha256"],maps.digest(dst))
                    with zipfile.ZipFile(dst) as z:
                        self.assertIsNone(z.testzip())
                        self.assertEqual(z.read("header.json"),payload["header.json"])
                        self.assertEqual(z.read("surface_terrain.json"),payload["surface_terrain.json"])
                        self.assertEqual(json.loads(z.read("objects.json")),patch_objects(old,n))
            self.assertEqual(src.read_bytes(),before)
    def test_private_map_symlink(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            original=root/"original"
            original.mkdir()
            (original/"sentinel").write_text("unchanged")
            for part in ("Maps","gym"):
                slot=root/part
                slot.mkdir()
                link=slot/"Maps"
                if part=="gym":
                    link.mkdir()
                    link=link/"gym"
                link.symlink_to(original,target_is_directory=True)
                dest=maps.private_map_dir(slot)
                (dest/"lesson.vmap").write_text("private")
                self.assertEqual(dest,slot/"Maps/gym")
                self.assertTrue(dest.resolve().is_relative_to(slot.resolve()))
                self.assertFalse((original/"lesson.vmap").exists())
                self.assertEqual((original/"sentinel").read_text(),"unchanged")

if __name__=="__main__":
    unittest.main()
