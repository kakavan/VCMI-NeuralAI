#!/usr/bin/env python3
"""R25: cross-round client preview of a fixed historical pair, no server mutation."""
import argparse
from pathlib import Path
from round049_patch import patch_header

DECL=r'''
DLL_LINKAGE std::vector<std::byte> checkpoint049SerializeBattle(const BattleInfo &);
DLL_LINKAGE std::string checkpoint049DerivedProof(const BattleInfo &);
using ViewBonusBytes049 = std::vector<std::vector<std::byte>>;
DLL_LINKAGE ViewBonusBytes049 checkpoint049CaptureBonusLists(const BattleInfo &);
DLL_LINKAGE void checkpoint049ApplyViewRound(BattleInfo &, int, int, const std::vector<std::byte> &, const ViewBonusBytes049 &);
'''
LIB=r'''
using ViewBonusBytes049 = std::vector<std::vector<std::byte>>;
namespace
{
std::vector<std::byte> captureList049(const CBonusSystemNode & node)
{
	CMemorySerializer mem;
	mem.oser & node.getExportedBonusList();
	return mem.extractBuffer();
}
bool simpleViewBonus049(const std::shared_ptr<Bonus> & b)
{
	return b && !b->propagator && !b->limiter && !b->updater && !b->propagationUpdater;
}
}
DLL_LINKAGE ViewBonusBytes049 checkpoint049CaptureBonusLists(const BattleInfo & battle)
{
	ViewBonusBytes049 result{captureList049(battle)};
	for(const auto & unit : battle.stacks) result.push_back(captureList049(*unit));
	return result;
}
DLL_LINKAGE void checkpoint049ApplyViewRound(BattleInfo & battle, int round, int actor,
	const std::vector<std::byte> & units, const ViewBonusBytes049 & wanted)
{
	if(round < 1 || battle.getTacticDist() != 0 || battle.stacks.size()!=14 || wanted.size()!=15)
		throw std::runtime_error("049 view round scope");
	std::vector<CBonusSystemNode *> nodes{&battle};
	for(const auto & unit : battle.stacks) nodes.push_back(unit.get());
	std::vector<std::pair<CBonusSystemNode *, BonusList>> replacements;
	for(size_t i=0;i<nodes.size();++i)
	{
		auto & node = *nodes[i];
		if(captureList049(node)==wanted[i]) continue;
		for(const auto & b : node.getExportedBonusList())
			if(!simpleViewBonus049(b)) throw std::runtime_error("049 view complex original bonus");
		BonusList list;
		CMemorySerializer reader(wanted[i]);
		reader.iser & list;
		if(!reader.isFullyRead()) throw std::runtime_error("049 view bonus trailing bytes");
		for(const auto & b : list)
			if(!simpleViewBonus049(b)) throw std::runtime_error("049 view complex target bonus");
		replacements.emplace_back(&node,std::move(list));
	}
	for(auto & entry : replacements)
	{
		auto & node = *entry.first;
		std::vector<std::shared_ptr<Bonus>> previous;
		for(const auto & b : node.getExportedBonusList()) previous.push_back(b);
		for(const auto & b : previous) node.removeBonus(b);
		for(const auto & b : entry.second) node.addNewBonus(b);
		node.nodeHasChanged();
	}
	battle.checkpoint049ProbeSetRound(round);
	checkpoint049LoadLiveUnits(battle,round,actor,units);
	if(checkpoint049CaptureBonusLists(battle)!=wanted)
		throw std::runtime_error("049 view bonus list mismatch");
}
'''
def once(s,a,b):
    if s.count(a)!=1:raise ValueError('viewround anchor: '+a)
    return s.replace(a,b,1)
def patch_client(s):
    if 'CLIENT_VIEWROUND_MATCH' in s:raise ValueError('already patched')
    s=once(s,'if(++prompt >= 5 && prompt <= 6)','if(++prompt == 5 || prompt == 19)')
    s=once(s,'live->getRound() != 1','live->getRound() != (prompt == 5 ? 1 : 3)')
    s=once(s,'if(unit->isGhost() || (!unit->alive() && unit->unitId() != 1))','if(unit->isGhost())')
    s=once(s,'DLL_LINKAGE void checkpoint049LoadLiveUnits(BattleInfo &, int, int, const std::vector<std::byte> &);','DLL_LINKAGE void checkpoint049LoadLiveUnits(BattleInfo &, int, int, const std::vector<std::byte> &);\n'+DECL)
    s=once(s,'int actor;\n\t\t\t\tstd::vector<std::byte> units;','int actor;\n\t\t\t\tint round;\n\t\t\t\tstd::vector<std::byte> battle;\n\t\t\t\tViewBonusBytes049 bonuses;\n\t\t\t\tstd::string derived;\n\t\t\t\tstd::vector<std::byte> units;')
    s=once(s,'result.actor = live->getActiveStackID();','result.actor = live->getActiveStackID();\n\t\t\t\tresult.round = live->getRound();\n\t\t\t\tresult.battle = checkpoint049SerializeBattle(*live);\n\t\t\t\tresult.bonuses = checkpoint049CaptureBonusLists(*live);\n\t\t\t\tresult.derived = checkpoint049DerivedProof(*live);')
    s=once(s,'actual.units != wanted.units || actual.proof != wanted.proof || actual.facing != wanted.facing','actual.units != wanted.units || actual.proof != wanted.proof || actual.facing != wanted.facing\n\t\t\t\t\t|| actual.round != wanted.round || actual.battle != wanted.battle\n\t\t\t\t\t|| actual.bonuses != wanted.bonuses || actual.derived != wanted.derived')
    s=once(s,'write(label + "-active.txt", std::to_string(wanted.actor) + "\\n");','write(label + "-active.txt", std::to_string(wanted.actor) + "\\n");\n\t\t\t\twrite(label + "-round.txt", std::to_string(wanted.round) + "\\n");\n\t\t\t\twrite(label + "-state.txt", "BATTLE UNITS BONUSES DERIVED MATCH\\n");')
    s=once(s,'checkpoint049LoadLiveUnits(*live, 1, wanted.actor, wanted.units);','checkpoint049ApplyViewRound(*live, wanted.round, wanted.actor, wanted.units, wanted.bonuses);')
    s=once(s,'CLIENT_CORPSE_MATCH 9 11','CLIENT_VIEWROUND_MATCH 9 34')
    return s
def patch_stacks(s):
    return once(s,'unit->isGhost() || (!unit->alive() && unit->unitId()!=1) || unit->initialPosition < 0','unit->isGhost() || unit->initialPosition < 0')
def patch_library(s):
    if 'checkpoint049CaptureBonusLists' in s:raise ValueError('already patched')
    if 'checkpoint049LoadLiveUnits' not in s:raise ValueError('missing live loader')
    return s+'\n'+LIB
def main():
    p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('stage',type=Path);a=p.parse_args()
    pairs=[('client/CPlayerInterface.cpp',patch_client),('client/battle/BattleStacksController.cpp',patch_stacks),('lib/battle/BattleInfo.cpp',patch_library)]
    outputs={a.stage/path:fn((a.stage/path).read_text()) for path,fn in pairs}
    hdr='lib/battle/BattleInfo.h'
    outputs[a.stage/hdr]=patch_header((a.source/hdr).read_text())
    for path,s in outputs.items():
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(s)
if __name__=='__main__':main()
