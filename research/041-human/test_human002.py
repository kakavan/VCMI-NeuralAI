#!/usr/bin/env python3
import argparse,unittest
from pathlib import Path
from human002_source import Source,ROOTS,native
from human045 import choose
class Tests(unittest.TestCase):
    def test_native_mapping_and_normalization(self):
        step=dict(step=1,side=0,actor=2,native_type=8,targets=['36','49'])
        facts=dict(actor='0:2',stacks=[dict(id='0:2',hexes=[60,61]),dict(id='1:1',hexes=[44])],
            actions={'17':dict(actor='0:2',type=3,target='1:1',end_hexes=[30,31]),'18':dict(actor='0:2',type=3,target='1:1',end_hexes=[31,32])})
        self.assertEqual(choose(step,facts),17)
        facts['actions']['19']=dict(facts['actions']['17'])
        with self.assertRaises(ValueError):choose(step,facts)
    def test_source(self):
        s=Source(ARCHIVE)
        self.assertEqual(len(s.steps),92)
        self.assertEqual(len(s.ai_by_step),44)
        self.assertEqual([s.rounds[i-1] for i,_ in ROOTS],[1,1,1,4,6,6])
        self.assertEqual([s.steps[i-1]['native_type'] for i,_ in ROOTS],[6,5,5,8,8,8])
        self.assertEqual(s.report['outcome']['winner'],0)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('archive',type=Path);a=p.parse_args();ARCHIVE=a.archive
    unittest.main(argv=['test_human002','-v'])
