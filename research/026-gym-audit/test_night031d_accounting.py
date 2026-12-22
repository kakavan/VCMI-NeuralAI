import unittest
from night031d_accounting import evidence_counts

class Tests(unittest.TestCase):
    def test_quarantine_and_excluded(self):
        p={"status":"PASS"}
        lanes=[{"status":"PASS","runs":[p,p]},{"status":"quarantined","runs":[p]},{"status":"excluded","runs":[p]}]
        self.assertEqual(evidence_counts(lanes,[p]*4+[{"status":"QUARANTINED"}]),{"verified_battles":4,"tempo_eligible_battles":3,"quarantined_verified_battles":1,"other_noneligible_verified_battles":0})
    def test_partial(self):
        p={"status":"PASS"}
        self.assertEqual(evidence_counts([{"status":"partial","runs":[p]}],[p])["other_noneligible_verified_battles"],1)
    def test_mismatch(self):
        with self.assertRaises(ValueError):evidence_counts([{"status":"PASS","runs":[{"status":"PASS"}]}],[])
    def test_unverified(self):
        with self.assertRaises(ValueError):evidence_counts([{"status":"PASS","runs":[{"status":"failed"}]}],[{"status":"failed"}])
if __name__=="__main__":unittest.main()
