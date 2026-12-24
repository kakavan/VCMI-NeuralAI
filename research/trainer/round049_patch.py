#!/usr/bin/env python3
"""R23: cross-round restoration only inside the R22 isolated probe."""
import argparse
from pathlib import Path
HEADER='public:\n\tBattleID battleID = BattleID(0);'
PAIRS='{{5,1},{13,11},{15,13}}'
def once(s,a,z):
    if s.count(a)!=1:raise ValueError('round patch anchor: '+a)
    return s.replace(a,z,1)
def patch_header(s):
    if 'checkpoint049ProbeSetRound' in s:raise ValueError('already patched')
    return once(s,HEADER,'public:\n\t// Experimental private-build probe; never advance the battle or send packets.\n\tvoid checkpoint049ProbeSetRound(int value) { round = value; nodeHasChanged(); }\n\tBattleID battleID = BattleID(0);')
def patch_library(s):
    if 'checkpoint049ProbeSetRound' in s:raise ValueError('already patched')
    # Change only R22 probe, not the existing same-round loader or original replay checks.
    i=s.index('DLL_LINKAGE void checkpoint049BonusProbe(')
    prefix=s[:i];s=s[i:]
    s=once(s,PAIRS,'{{20,18},{36,34},{73,72},{73,1}}')
    s=once(s,'dst->getRound() != 1','dst->getRound() < 1')
    s=once(s,'src->getRound() != dst->getRound()','src->getRound() < 1 || src->getRound() >= dst->getRound()')
    s=once(s,'const int actor = dst->getActiveStackID();','const int actor = dst->getActiveStackID();\n\t\t\t\t\t\tconst int currentRound = dst->getRound();\n\t\t\t\t\t\tconst int targetRound = src->getRound();\n\t\t\t\t\t\tmark("rounds " + std::to_string(currentRound) + " " + std::to_string(targetRound));')
    s=once(s,'const Root049 & state, int active','const Root049 & state, int active, int round')
    s=once(s,'checkpoint049LoadLiveUnits(*dst,1,active,state.units);','dst->checkpoint049ProbeSetRound(round);\n\t\t\t\t\t\t\tcheckpoint049LoadLiveUnits(*dst,round,active,state.units);')
    s=once(s,'apply(target,src->getActiveStackID());','apply(target,src->getActiveStackID(),targetRound);')
    s=once(s,'apply(current,actor);','apply(current,actor,currentRound);')
    return prefix+s
def main():
    p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('stage',type=Path);a=p.parse_args()
    header='lib/battle/BattleInfo.h';lib=a.stage/'lib/battle/BattleInfo.cpp'
    outputs={a.stage/header:patch_header((a.source/header).read_text()),lib:patch_library(lib.read_text())}
    for path,s in outputs.items():
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(s)
if __name__=='__main__':main()
