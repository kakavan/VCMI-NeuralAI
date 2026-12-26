#!/usr/bin/env python3
"""RANGED007: transfer R006 frozen factor rules, with no opponent-specific tuning."""
from ranged006_policy import FACTORS,BITS,candidate as original
from ranged001_policy import need
OPPONENTS=('base','raid','ranged','team')
TEAM_ANCHOR=('team','ranged',0)
DEF_ANCHOR=('raid','ranged',1)
ANCHORS=(TEAM_ANCHOR,DEF_ANCHOR)
CONTEXTS=tuple(('team',p,0) for p in OPPONENTS)+tuple((p,'ranged',1) for p in OPPONENTS)
SEEDS=tuple(range(995101,995117))
OLD_SEEDS=(994101,994102)
def masks(c):
    need(c in CONTEXTS,'context')
    return (0,1,4,5,7) if c[2]==0 else (0,1,2,3)
def seeds(c):
    need(c in CONTEXTS,'context')
    return SEEDS if c in ANCHORS else SEEDS[:8]
def primary_mask(c):
    need(c in CONTEXTS,'context')
    return 5 if c[2]==0 else 3
def candidate(factor,context,note,row,facts,z,t):
    need(context in CONTEXTS,'transfer context')
    # Only the focal tactic and side choose which previously frozen rule to use.
    # No policy choice uses the opponent's hidden policy name or RNG.
    return original(factor,TEAM_ANCHOR if context[2]==0 else DEF_ANCHOR,note,row,facts,z,t)
