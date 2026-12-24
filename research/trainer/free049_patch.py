#!/usr/bin/env python3
"""R20: keep verified opening, permit subsequent normal human prompts."""
import argparse
from pathlib import Path
from continue049_patch import HANDOFF

def once(s,a,z):
    if s.count(a)!=1:raise ValueError('free-play anchor: '+a)
    return s.replace(a,z,1)
def patch_client(s):
    if 'VCMI_FREE049_DIR' in s:raise ValueError('already patched')
    anchor='if(stack->unitId() != 2 || stack->unitSide() != BattleSide::ATTACKER || std::filesystem::exists(base / "human-handoff.txt"))'
    insert=r'''if(std::getenv("VCMI_FREE049_DIR") && std::filesystem::exists(base / "human-handoff.txt"))
			{
				if(stack->unitSide() != BattleSide::ATTACKER)
					throw std::runtime_error("049 unexpected free human side");
				battleInt->stackActivated(stack);
				return;
			}
			'''
    return once(s,anchor,insert+anchor)
def patch_server(s):
    if 'VCMI_FREE049_DIR' in s:raise ValueError('already patched')
    # Historical R12 fixture probes at action 17/32/33/72 must not run on a new branch.
    s=once(s,'recordAction049 = sequence049 == 1 || sequence049 == 17 || sequence049 == 32 || sequence049 == 33;',
             'recordAction049 = sequence049 == 1 || (!std::getenv("VCMI_FREE049_DIR") && (sequence049 == 17 || sequence049 == 32 || sequence049 == 33));')
    s=once(s,'if(sequence049 == 1 || sequence049 == 17 || sequence049 == 32 || sequence049 == 33 || sequence049 == 72)',
             'if(sequence049 == 1 || (!std::getenv("VCMI_FREE049_DIR") && (sequence049 == 17 || sequence049 == 32 || sequence049 == 33 || sequence049 == 72)))')
    old='(checkpoint049.filename() == "4" || checkpoint049.filename() == "5")'
    new='(checkpoint049.filename() == "4" || (!std::getenv("VCMI_FREE049_DIR") && checkpoint049.filename() == "5"))'
    if s.count(old)!=2:raise ValueError('free action capture anchors')
    # R19 step4 verified; step5 and later may be arbitrary, including lethal actions.
    s=s.replace(old,new)
    anchor="\tresultProcessor->setBattleResult(battle, resultType, victoriusSide);"
    return once(s,anchor,TERMINAL+anchor)
TERMINAL=r'''
	if(std::getenv("VCMI_FREE049_DIR"))
	{
		std::ofstream out(labFile019("castle-terminal.txt"));
		out.exceptions(std::ios::badbit | std::ios::failbit);
		out << static_cast<int>(victoriusSide) << " " << static_cast<int>(resultType) << std::endl;
		for(const auto * unit : battle.battleGetStacksIf([](const CStack *){ return true; }))
			out << unit->unitId() << ":" << static_cast<int>(unit->unitSide()) << ":" << unit->unitType()->getJsonKey() << ":" << unit->getCount() << "@" << unit->getPosition().toInt() << std::endl;
		out.close();
	}
'''
def main():
    p=argparse.ArgumentParser();p.add_argument('stage',type=Path);a=p.parse_args()
    pairs=[(a.stage/'server/battles/BattleProcessor.cpp',patch_server),(a.stage/'client/CPlayerInterface.cpp',patch_client)]
    changed=[(p,fn(p.read_text())) for p,fn in pairs]
    for p,s in changed:p.write_text(s)
if __name__=='__main__':main()
