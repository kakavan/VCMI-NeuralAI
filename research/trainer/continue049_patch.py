#!/usr/bin/env python3
"""R19: preserve actual state after two additional native decisions; hand control to human."""
import argparse
from pathlib import Path
from commit049_patch import NEXT
ACTION='\tbool result = actionsProcessor->makePlayerBattleAction(*battle, player, ba);'
CLIENT='\tif(const auto * replay = std::getenv("VCMI_REPLAY042_HUMAN"))'
CAPTURE=r'''
	if(std::getenv("VCMI_CONTINUE049_DIR") && (checkpoint049.filename() == "4" || checkpoint049.filename() == "5"))
		recordAction049 = true;
'''
HANDOFF=r'''
	if(const auto * dir = std::getenv("VCMI_CONTINUE049_DIR"))
	{
		const auto base = std::filesystem::path(dir);
		if(std::filesystem::exists(base / "preview" / "commit-request.txt"))
		{
			if(stack->unitId() != 2 || stack->unitSide() != BattleSide::ATTACKER || std::filesystem::exists(base / "human-handoff.txt"))
				throw std::runtime_error("049 unexpected continued human prompt");
			battleInt->stackActivated(stack);
			const auto callback = cb->getBattle(battleID);
			const auto * battle = dynamic_cast<const BattleInfo *>(callback->getBattle());
			if(!battle || battle->getRound() != 1 || battle->getActiveStackID() != 2
				|| battleInt->stacksController->getActiveStack() != stack)
				throw std::runtime_error("049 continuation UI actor");
			std::string proof;
			checkpoint049SerializeUnits(*battle, proof);
			std::ofstream out(base / "human-handoff.txt");
			out.exceptions(std::ios::badbit | std::ios::failbit);
			out << "1 2\n" << proof;
			out.close();
			return; // Normal GUI is enabled; no scripted human action.
		}
	}
'''
def once(s,a,b):
    if s.count(a)!=1:raise ValueError('continuation anchor: '+a)
    return s.replace(a,b,1)
def patch_server(s):
    if 'VCMI_CONTINUE049_DIR' in s:raise ValueError('already patched')
    s=once(s,ACTION,CAPTURE+ACTION)
    old='if(std::getenv("VCMI_COMMIT049_DIR") && checkpoint049.filename() == "3")'
    new='if(std::getenv("VCMI_COMMIT049_DIR") && (checkpoint049.filename() == "3" || (std::getenv("VCMI_CONTINUE049_DIR") && (checkpoint049.filename() == "4" || checkpoint049.filename() == "5"))))'
    return once(s,old,new)
def patch_client(s):
    if 'VCMI_CONTINUE049_DIR' in s:raise ValueError('already patched')
    return '#include <filesystem>\n'+once(s,CLIENT,HANDOFF+CLIENT)
def main():
    p=argparse.ArgumentParser();p.add_argument('stage',type=Path);a=p.parse_args()
    pairs=[(a.stage/'server/battles/BattleProcessor.cpp',patch_server),(a.stage/'client/CPlayerInterface.cpp',patch_client)]
    outputs=[(p,fn(p.read_text())) for p,fn in pairs]
    for p,s in outputs:p.write_text(s)
if __name__=='__main__':main()
