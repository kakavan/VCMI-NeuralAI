#!/usr/bin/env python3
"""Offline tests of rewind prefix and manifest boundary; no game launch."""
import tempfile
import unittest
from pathlib import Path
import json
from trainer048 import prefix,prompts,load_package,KNOWN,SCENARIO
from import_human041 import NAMES,QTY
def action(side,actor,kind,targets=''):
    stacks=' | '.join(f'{i}:{i//7}:core:{NAMES[i%7]}:{QTY[i%7]}@{1+i}' for i in range(14))
    return f"ACTION {{BattleAction: side '{side}', stackNumber '{actor}', actionType '{kind}', actionSubtype '-1', target {{{targets}}}}} valid=1 | "+stacks
class Tests(unittest.TestCase):
    def setUp(self):
        self.obs=['PROMPT 6',action(0,6,6),action(1,13,7),'PROMPT 2',action(0,2,7),'PROMPT 5']
        self.dec=[dict(serial=1,history=1,actor='1:6',chosen=100,request_sha256='a'*64)]
    def test_first(self):
        b=prefix(self.obs,0,self.dec);self.assertEqual((b['moves'],b['step'],b['actor'],b['refs']),(b'',1,6,[]))
    def test_later(self):
        b=prefix(self.obs,3,self.dec);self.assertEqual(b['moves'],b'6 6 0\n');self.assertEqual(b['step'],3);self.assertEqual(b['refs'],self.dec);self.assertEqual(b['expected'],self.obs[:4])
    def test_previous_branch(self):
        b=prefix(self.obs,5,self.dec);self.assertEqual(b['moves'],b'6 6 0\n2 7 0\n')
    def test_invalid_target(self):
        with self.assertRaises(ValueError):prefix(self.obs,1,self.dec)
    def test_missing_ai(self):
        with self.assertRaises(ValueError):prefix(self.obs,3,[])
    def test_wrong_ai(self):
        with self.assertRaises(ValueError):prefix(self.obs,3,[dict(self.dec[0],history=2)])
    def test_history(self):
        self.assertEqual(prompts(self.obs),[(0,1,6),(3,3,2),(5,4,5)])
    def test_default(self):
        with tempfile.TemporaryDirectory() as td:
            m,w=load_package(Path(td),None);self.assertEqual(m['sha256'],KNOWN);self.assertEqual(w.name,'weights.json')
    def test_package_boundary(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'manifest.json'
            m=dict(schema=1,id='candidate',adapter='castle-native039-v1',scenario=SCENARIO,sha256=KNOWN,weights='weights.json')
            p.write_text(json.dumps(m));self.assertEqual(load_package(Path(td),p)[1],Path(td)/'weights.json')
            m['weights']='../weights.json';p.write_text(json.dumps(m))
            with self.assertRaises(ValueError):load_package(Path(td),p)
if __name__=='__main__':unittest.main()
