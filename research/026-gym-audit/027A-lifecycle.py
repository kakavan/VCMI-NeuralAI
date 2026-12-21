#!/usr/bin/env python3
"""027A.1: allow a bounded normal wrapper/namespace exit; never accept forced cleanup."""
import os
import signal
import subprocess
import time

def group_exists(pgid):
    try:
        os.killpg(pgid,0)
        return True
    except ProcessLookupError:
        return False

def wait_for_group_exit(pgid,grace=2.0):
    started=time.monotonic()
    initial=group_exists(pgid)
    alive=initial
    while alive:
        left=grace-(time.monotonic()-started)
        if left<=0:
            break
        time.sleep(min(0.025,left))
        alive=group_exists(pgid)
    return initial,alive,time.monotonic()-started

def kill_group(pgid):
    try:
        os.killpg(pgid,signal.SIGKILL)
    except ProcessLookupError:
        pass

def invoke(cmd,env,log,timeout=240,grace=2.0):
    started=time.monotonic()
    with log.open("xb") as f:
        proc=subprocess.Popen(cmd,env=env,stdout=f,stderr=subprocess.STDOUT,
                              stdin=subprocess.DEVNULL,start_new_session=True)
        expired=False
        forced=False
        try:
            try:
                proc.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                expired=True
                forced=True
                kill_group(proc.pid)
                proc.wait(timeout=10)
            initial,leftover,drain=wait_for_group_exit(proc.pid,grace)
            if leftover:
                forced=True
                kill_group(proc.pid)
                _,still_present,_=wait_for_group_exit(proc.pid,1.0)
            else:
                still_present=False
        except BaseException:
            kill_group(proc.pid)
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=10)
            raise
    # leftover_group means persistent beyond the grace period, even if killed.
    return dict(returncode=proc.returncode,timeout=expired,
                group_present_at_exit=initial,group_drain_seconds=drain,
                leftover_group=leftover,forced_cleanup=forced,
                group_present_after_cleanup=still_present,
                elapsed=time.monotonic()-started)
