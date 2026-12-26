#!/usr/bin/env python3
import unittest
import snapshot002 as B
class Tests(unittest.TestCase):
    def test_stats(self):
        rows=[dict(process_wall_seconds=2,executed_decisions=10,prefix_omitted=5,mem_available_kib=100),
              dict(process_wall_seconds=4,executed_decisions=20,prefix_omitted=5,mem_available_kib=90)]
        z=B.stats(rows,6)
        self.assertEqual((z['battles_per_min'],z['decisions'],z['prefix_omitted'],z['median_lane_seconds'],z['min_mem_available_kib']),(20,30,10,3,90))
    def test_compare_replay(self):
        c=dict(reference_decisions=12,reference_decision_sha256='d',reference_native_sha256='n',terminal=[1])
        z=dict(status='PASS',decisions=12,decision_sha256='d',native_sha256='n',terminal=[1])
        B.compare(c,'replay',z)
        with self.assertRaises(ValueError):B.compare(c,'replay',dict(z,native_sha256='bad'))
    def test_compare_cold(self):
        old={k:1 for k in B.SEED_KEYS}
        c=dict(expected={0:old,960101:old},step=3,root_request_sha256='root')
        z=dict(old,status='PASS',bootstrap_actions=0,prefix_omitted=2,snapshot_sha256='root')
        B.compare(c,'cold',z)
        B.compare(c,'cold',z,960101)
        with self.assertRaises(ValueError):B.compare(c,'cold',dict(z,bootstrap_actions=1))
        with self.assertRaises(ValueError):B.compare(c,'cold',dict(z,roll=2),960101)
if __name__=='__main__':unittest.main()
