#!/usr/bin/env python3
"""049A1 capture-only checkpoint probe; never restore a live battle."""
import argparse
from pathlib import Path
FUNCTION='bool BattleProcessor::makePlayerBattleAction(const BattleID & battleID, PlayerColor player, const BattleAction &ba)\n{'
ACTION='\tbool result = actionsProcessor->makePlayerBattleAction(*battle, player, ba);'
CAPTURE=r'''
	std::filesystem::path checkpoint049;
	if(const auto * directory = std::getenv("VCMI_CHECKPOINT049_DIR"))
	{
		static unsigned sequence049 = 0;
		const std::filesystem::path base(directory);
		if(!std::filesystem::is_directory(base))
			throw std::runtime_error("049 checkpoint directory missing");
		checkpoint049 = base / std::to_string(++sequence049);
		if(!std::filesystem::create_directory(checkpoint049))
			throw std::runtime_error("049 checkpoint already exists");
		// Serialize only. Never copy or replace a live BattleInfo.
		auto captureBattle = [&]()
		{
			return checkpoint049SerializeBattle(*battle);
		};
		auto captureRandomizer = [](GameRandomizer & rng)
		{
			CMemorySerializer mem;
			mem.oser & rng;
			return mem.extractBuffer();
		};
		auto battleBytes = captureBattle();
		std::string unitProof, repeatProof;
		auto unitBytes = checkpoint049SerializeUnits(*battle, unitProof);
		if(unitBytes != checkpoint049SerializeUnits(*battle, repeatProof) || unitProof != repeatProof)
			throw std::runtime_error("049 repeated unit capture mismatch");
		auto rngBytes = captureRandomizer(*gameHandler->randomizer);
		if(battleBytes != captureBattle() || rngBytes != captureRandomizer(*gameHandler->randomizer))
			throw std::runtime_error("049 repeated serialization mismatch");
		// Restore only an independent randomizer with the same read-only game callback.
		GameRandomizer independent(gameHandler->gameInfo());
		CMemorySerializer reader(rngBytes);
		reader.iser & independent;
		if(!reader.isFullyRead() || captureRandomizer(independent) != rngBytes)
			throw std::runtime_error("049 randomizer roundtrip mismatch");
		auto writeBlob = [&](const char * name, const std::vector<std::byte> & bytes)
		{
			if(bytes.empty() || bytes.size() > 64ULL * 1024 * 1024)
				throw std::runtime_error("049 invalid checkpoint size");
			const auto dst = checkpoint049 / name;
			const auto tmp = dst.string() + ".tmp";
			std::ofstream out(tmp, std::ios::binary);
			out.exceptions(std::ios::badbit | std::ios::failbit);
			out.write(reinterpret_cast<const char *>(bytes.data()), static_cast<std::streamsize>(bytes.size()));
			out.close();
			std::filesystem::rename(tmp, dst);
		};
		writeBlob("battle.bin", battleBytes);
		writeBlob("units.bin", unitBytes);
		std::ofstream units(checkpoint049 / "units.txt");
		units.exceptions(std::ios::badbit | std::ios::failbit);
		units << unitProof;
		units.close();
		writeBlob("randomizer.bin", rngBytes);
		std::ofstream meta(checkpoint049 / "before.txt");
		meta.exceptions(std::ios::badbit | std::ios::failbit);
		meta << battle->getRound() << " " << battle->getActiveStackID() << "\n" << ba.toString() << "\n";
		meta.close();
	}
'''
AFTER=r'''
	if(!checkpoint049.empty())
	{
		std::ofstream receipt(checkpoint049 / "accepted.txt");
		receipt.exceptions(std::ios::badbit | std::ios::failbit);
		receipt << (result ? 1 : 0) << "\n";
		receipt.close();
	}
'''
def patch(source):
    if source.count(FUNCTION)!=1 or 'VCMI_CHECKPOINT049_DIR' in source:raise ValueError('function anchor mismatch')
    pos=source.index(FUNCTION)
    tail=source[pos:]
    if tail.count(ACTION)!=1:raise ValueError('action anchor mismatch')
    return ('#include <cstdlib>\n#include <filesystem>\n#include <fstream>\n'
            '#include "../../lib/serializer/CMemorySerializer.h"\n'
            '#include "../../lib/callback/GameRandomizer.h"\n'
            +source[:pos]+'DLL_LINKAGE std::vector<std::byte> checkpoint049SerializeBattle(const BattleInfo & battle);\nDLL_LINKAGE std::vector<std::byte> checkpoint049SerializeUnits(const BattleInfo & battle, std::string & proof);\n\n'+tail.replace(ACTION,CAPTURE+ACTION+AFTER,1))
LIB_ANCHOR='#include "BattleInfo.h"\n'
LIB_HEADERS=(
    '#include "../serializer/CMemorySerializer.h"\n'
    '#include "../bonuses/BonusParameters.h"\n'
    '#include "../bonuses/Propagators.h"\n'
    '#include "../bonuses/Updaters.h"\n'
    '#include "../CStack.h"\n'
    '#include "../json/JsonNode.h"\n'
    '#include <sstream>\n'
)
LIB_CAPTURE=r'''
// Instantiate battle serialization inside libvcmi; internal ID encoders are not exported.
DLL_LINKAGE std::vector<std::byte> checkpoint049SerializeBattle(const BattleInfo & battle)
{
	CMemorySerializer mem;
	mem.oser & battle;
	// BattleInfo::serialize omits layout. Record explicit layout fields.
	const auto layout = battle.getLayout();
	for(auto side : {BattleSide::ATTACKER, BattleSide::DEFENDER})
	{
		for(const auto & hex : layout.units[side]) mem.oser & hex;
		for(const auto & hex : layout.warMachines[side]) mem.oser & hex;
		mem.oser & layout.commanders[side];
	}
	mem.oser & layout.tacticsAllowed;
	mem.oser & layout.obstaclesAllowed;
	return mem.extractBuffer();
}

// CStack::serialize intentionally omits CUnitState. Capture it separately,
// through detached copies, using the existing unit-state JSON API.
DLL_LINKAGE std::vector<std::byte> checkpoint049SerializeUnits(const BattleInfo & battle, std::string & proof)
{
	using Row = std::pair<uint32_t, JsonNode>;
	std::vector<Row> states;
	for(const auto & stack : battle.stacks)
	{
		auto copy = stack->acquireState();
		states.emplace_back(stack->unitId(), copy->save());
	}
	CMemorySerializer mem;
	mem.oser & states;
	auto bytes = mem.extractBuffer();
	CMemorySerializer reader(bytes);
	std::vector<Row> restored;
	reader.iser & restored;
	if(!reader.isFullyRead() || restored != states)
		throw std::runtime_error("049 unit bytes roundtrip mismatch");
	std::ostringstream out;
	for(size_t i=0; i<restored.size(); ++i)
	{
		const auto & stack = battle.stacks.at(i);
		auto copy = stack->acquireState();
		copy->load(restored[i].second);
		if(restored[i].first != stack->unitId() || !(copy->save() == states[i].second)
			|| copy->getCount() != stack->getCount()
			|| copy->getPosition() != stack->getPosition()
			|| copy->getFirstHPleft() != stack->getFirstHPleft()
			|| copy->getAvailableHealth() != stack->getAvailableHealth()
			|| copy->getTurnStatus() != stack->getTurnStatus())
			throw std::runtime_error("049 detached unit restore mismatch");
		out << stack->unitId() << " " << static_cast<int>(stack->unitSide()) << " "
			<< copy->getCount() << " " << copy->getPosition().toInt() << " "
			<< copy->getFirstHPleft() << " " << copy->getAvailableHealth() << "\n";
	}
	proof = out.str();
	return bytes;
}
'''
def patch_library(source):
    if source.count(LIB_ANCHOR)!=1 or 'checkpoint049SerializeBattle' in source:
        raise ValueError('library anchor mismatch')
    return source.replace(LIB_ANCHOR,LIB_ANCHOR+LIB_HEADERS,1)+'\n'+LIB_CAPTURE

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('out',type=Path)
    p.add_argument('--library',action='store_true');a=p.parse_args()
    if a.out.exists():raise ValueError('patch output exists')
    a.out.write_text((patch_library if a.library else patch)(a.source.read_text()))
