#!/usr/bin/env python3
"""Use exactly the confirmed RANGED006 worker and memory/intervention protocol."""
import ranged006_worker as R6
from ranged007_policy import CONTEXTS,candidate
if __name__=='__main__':
    R6.CONTEXTS=CONTEXTS
    R6.candidate=candidate
    R6.main()
