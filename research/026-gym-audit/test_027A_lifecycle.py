#!/usr/bin/env python3
"""Test lifecycle gate without VCMI; deterministic mock for process-group races."""
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

spec=importlib.util.spec_from_file_location("lifecycle",Path(__file__).with_name("027A-lifecycle.py"))
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

class LifecycleTests(unittest.TestCase):
    def run_child(self,code,**kw):
        with tempfile.TemporaryDirectory() as d:
            return m.invoke([sys.executable,"-c",code],os.environ.copy(),Path(d)/"process.log",**kw)

    def test_normal_exit(self):
        r=self.run_child("pass")
        self.assertEqual(r["returncode"],0)
        self.assertFalse(r["forced_cleanup"] or r["leftover_group"] or r["timeout"])

    def test_nonzero_exit(self):
        r=self.run_child("raise SystemExit(7)")
        self.assertEqual(r["returncode"],7)
        self.assertFalse(r["timeout"])

    def test_real_timeout(self):
        r=self.run_child("import time; time.sleep(10)",timeout=0.1,grace=0.1)
        self.assertTrue(r["timeout"] and r["forced_cleanup"])
        self.assertNotEqual(r["returncode"],0)

    def test_transient_group(self):
        with patch.object(m,"group_exists",side_effect=[True,True,False]):
            initial,left,elapsed=m.wait_for_group_exit(1,0.5)
        self.assertTrue(initial)
        self.assertFalse(left)

    def test_persistent_group(self):
        with patch.object(m,"group_exists",return_value=True):
            initial,left,elapsed=m.wait_for_group_exit(1,0.05)
        self.assertTrue(initial and left)
        self.assertGreaterEqual(elapsed,0.05)

    def test_forced_cleanup_not_accepted(self):
        with patch.object(m,"wait_for_group_exit",side_effect=[(True,True,2.0),(True,False,0.1)]),patch.object(m,"kill_group") as kill:
            r=self.run_child("pass")
        self.assertTrue(r["leftover_group"] and r["forced_cleanup"])
        self.assertFalse(r["group_present_after_cleanup"])
        kill.assert_called_once()

if __name__=="__main__":
    unittest.main()
