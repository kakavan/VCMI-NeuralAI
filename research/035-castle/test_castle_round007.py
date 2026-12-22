import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from castle_round007 import accepted_seeds, write_limit

class Tests(unittest.TestCase):
    def test_select(self):
        expected=range(380001,380009)
        rows=[{'seed':s,'status':'PASS' if i in (0,1,4,5) else 'ROUND_LIMIT'} for i,s in enumerate(expected)]
        self.assertEqual(accepted_seeds(rows,expected),{380001,380002,380005,380006})
        rows[0]['status']='ROUND_LIMIT'
        with self.assertRaises(ValueError):accepted_seeds(rows,expected)
        rows[0]['status']='FAILED'
        with self.assertRaises(ValueError):accepted_seeds(rows,expected)
    def test_persist(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);raw=b'{"nodes":{}}'
            with self.assertRaises(ValueError):write_limit(p,raw,29,0,0,380001,{'A':'a','B':'b'},8,30)
            write_limit(p,raw,30,0,0,380001,{'A':'a','B':'b'},8,30)
            m=json.loads((p/'round-limit.json').read_text())
            self.assertEqual(m['graph_sha256'],hashlib.sha256(raw).hexdigest())
            self.assertEqual((p/'round-limit-graph.json').read_bytes(),raw)
            with self.assertRaises(FileExistsError):write_limit(p,raw,30,0,0,380001,{'A':'a','B':'b'},8,30)

if __name__=='__main__':unittest.main()
