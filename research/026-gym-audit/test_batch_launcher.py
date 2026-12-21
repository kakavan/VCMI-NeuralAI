#!/usr/bin/env python3
"""Exercise the actual shell launcher with a fake runtime; no game started."""
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest

SCRIPT = Path(__file__).with_name("batch-pilot.sh").resolve()

class LaunchTest(unittest.TestCase):
    def trial(self, mode, expected, has_results):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/"root"
            lab=root/"programs/vcmi-gym026"
            gym=lab/"src"
            binpath=gym/"vcmi/rel/bin"
            for rel in ("libmlclient.so","data/Maps/gym/ml-mini.vmap","data/Data/H3bitmap.lod"):
                p=binpath/rel
                p.parent.mkdir(parents=True,exist_ok=True)
                p.touch()
            (root/"data/gym026").mkdir(parents=True)
            tools=Path(tmp)/"tools"
            tools.mkdir()
            git=tools/"git"
            git.write_text('#!/bin/sh\ncase "$2" in */vcmi) echo d5b2e438f2096acf8d9a23002c5e41459c1419ad;; *) echo 9cdfe841ba9aa6f72a9508ec0c2eafff97efd99b;; esac\n')
            git.chmod(0o755)
            py=lab/"venv313/bin/python"
            py.parent.mkdir(parents=True)
            py.write_text("#!"+sys.executable+"\n"+'''import os,sys,pathlib
args=sys.argv[1:]
if args[0]=="-m":
    assert args[1]=="py_compile"
    assert pathlib.Path(args[-1]).name=="batch-pilot.py"
    sys.exit(0)
assert args[0]=="-u"
assert pathlib.Path(args[1]).name=="batch-pilot.py",args
assert args[2]=="--out" and args[4]=="--control",args
mode=os.environ["MOCK_MODE"]
if mode!="early_failure":
    p=pathlib.Path(args[3])
    p.mkdir(parents=True)
    (p/"summary.json").write_text("{}")
sys.exit(2 if mode=="early_failure" else 7 if mode=="partial_failure" else 0)
''')
            py.chmod(0o755)
            env=dict(os.environ,PATH=str(tools)+os.pathsep+os.environ["PATH"],MOCK_MODE=mode)
            proc=subprocess.run(["bash",str(SCRIPT),str(root)],env=env,capture_output=True,text=True,timeout=20)
            self.assertEqual(proc.returncode,expected,proc.stdout+proc.stderr)
            archives=list((root/"archives").glob("*.tar.gz"))
            self.assertEqual(len(archives),1)
            with tarfile.open(archives[0]) as tf:
                self.assertIn("launch-status.txt",tf.getnames())
                self.assertEqual("results/summary.json" in tf.getnames(),has_results)
                self.assertIn(f"batch_exit={expected}",tf.extractfile("launch-status.txt").read().decode())
    def test_success(self):
        self.trial("success",0,True)
    def test_early_failure(self):
        self.trial("early_failure",2,False)
    def test_partial_failure(self):
        self.trial("partial_failure",7,True)

if __name__=="__main__":
    unittest.main()
