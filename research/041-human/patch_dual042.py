#!/usr/bin/env python3
"""Opt-in native two-sided branch capture. Prepare changes only; build wrapper restores source."""
import argparse
from pathlib import Path

FILES=('client/Client.cpp','AI/MMAI/BAI/v15/castle_native039.h',
       'AI/MMAI/BAI/v15/BAI_v15.cpp','server/battles/BattleProcessor.cpp')

def replace(s,a,b):
    if s.count(a)!=1:raise ValueError('source anchor mismatch: '+a[:120])
    return s.replace(a,b,1)

def transform(path,s):
    if path==FILES[0]:
        s=replace(s,'trainerHuman = color == army->getOwner();',
                    'trainerHuman = color == army->getOwner() && !std::getenv("VCMI_CASTLE_DUAL");')
        s=replace(s,'training && std::getenv("VCMI_TRAIN_ARMY"))',
                    'training && std::getenv("VCMI_TRAIN_ARMY") && !std::getenv("VCMI_CASTLE_DUAL"))')
    elif path==FILES[1]:
        s=replace(s,'    need(state.side == BattleSide::RIGHT_SIDE, "Castle expects defender AI");\n    const auto dir = fs::path(std::getenv("VCMI_CASTLE_NATIVE"));',
                    '''    const int side = static_cast<int>(state.side);
    need(side==0 || side==1, "Castle invalid side");
    const bool dual = std::getenv("VCMI_CASTLE_DUAL") != nullptr;
    need(dual || side==1, "Castle expects defender AI");
    const auto base = fs::path(std::getenv("VCMI_CASTLE_NATIVE"));
    const auto dir = dual ? base / ("side-" + std::to_string(side)) : base;''')
        s=replace(s,r'<< ",\"side\":1,\"round\":"',r'<< ",\"side\":" << side << ",\"round\":"')
    elif path==FILES[2]:
        s=replace(s,'\t\tcb->battleMakeUnitAction(bid, ToBattleAction(*battle, action, astack));',
                    '''		const auto chosen = ToBattleAction(*battle, action, astack);
		if(std::getenv("VCMI_CASTLE_DUAL"))
		{
			const auto dir = std::filesystem::path(std::getenv("VCMI_CASTLE_NATIVE")) / ("side-" + std::to_string(static_cast<int>(state->side)));
			std::ofstream out(dir / ("accepted-" + std::to_string(getActionTotalCalls) + ".txt"));
			out.exceptions(std::ios::badbit | std::ios::failbit);
			out << chosen.toString() << std::endl;
		}
		cb->battleMakeUnitAction(bid, chosen);''')
    elif path==FILES[3]:
        s=replace(s,'\tresultProcessor->setBattleResult(battle, resultType, victoriusSide);',
                    '''	if(std::getenv("VCMI_CASTLE_DUAL"))
	{
		if(resultType != EBattleResult::NORMAL) throw std::runtime_error("Castle nonnormal terminal");
		std::ofstream out(labFile019("castle-terminal.txt"));
		out.exceptions(std::ios::badbit | std::ios::failbit);
		out << static_cast<int>(victoriusSide) << " " << static_cast<int>(resultType) << std::endl;
		for(const auto * unit : battle.battleGetStacksIf([](const CStack *){ return true; }))
			out << unit->unitId() << ":" << static_cast<int>(unit->unitSide()) << ":" << unit->unitType()->getJsonKey() << ":" << unit->getCount() << "@" << unit->getPosition().toInt() << std::endl;
	}
	resultProcessor->setBattleResult(battle, resultType, victoriusSide);''')
    else:raise ValueError(path)
    return s

def main():
    p=argparse.ArgumentParser();p.add_argument('src',type=Path);p.add_argument('out',type=Path);a=p.parse_args()
    src=a.src.resolve()
    data={}
    for path in FILES:
        f=src/path
        if not f.is_file() or f.is_symlink() or not f.resolve().is_relative_to(src):raise ValueError('unsafe source '+path)
        data[path]=transform(path,f.read_text())
    for path,s in data.items():
        dest=a.out/path;dest.parent.mkdir(parents=True,exist_ok=True)
        if dest.exists():raise ValueError('patch output exists')
        dest.write_text(s)
    print('DUAL042_PATCH_PREPARED',flush=True)
if __name__=='__main__':main()
