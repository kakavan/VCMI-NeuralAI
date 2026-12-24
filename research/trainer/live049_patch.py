#!/usr/bin/env python3
"""R15: opt-in reversible in-place state experiment, same-round fixed battle only."""
import argparse
from pathlib import Path

ANCHOR='\t\twriteBlob("randomizer.bin", rngBytes);'
DECL='DLL_LINKAGE void checkpoint049LoadLiveUnits(BattleInfo & battle, int round, int active, const std::vector<std::byte> & bytes);'
SERVER=r'''
		// Native server action boundary, no packet dispatch during this probe.
		if(const auto * liveDir = std::getenv("VCMI_LIVE049_DIR"); liveDir && sequence049 <= 3)
		{
			auto & world = gameHandler->gameInfo().gameState();
			auto * live = world.getBattle(battleID);
			if(live != battle || live->getTacticDist() != 0 || live->battleIsFinished())
				throw std::runtime_error("049 live identity or scope");
			const auto directory = std::filesystem::path(liveDir) / std::to_string(sequence049);
			if(!std::filesystem::create_directory(directory))
				throw std::runtime_error("049 live directory collision");
			auto text = [&](const char * name, const std::string & value)
			{
				std::ofstream out(directory / name);
				out.exceptions(std::ios::badbit | std::ios::failbit);
				out << value;
				out.close();
			};
			auto blob = [&](const char * name, const std::vector<std::byte> & value)
			{
				std::ofstream out(directory / name, std::ios::binary);
				out.exceptions(std::ios::badbit | std::ios::failbit);
				out.write(reinterpret_cast<const char *>(value.data()), value.size());
				out.close();
			};
			const int currentRound = live->getRound();
			const int currentActive = live->getActiveStackID();
			const auto currentDerived = checkpoint049DerivedProof(*live);
			const auto currentWorld = world.saveToMemory();
			text("derived.txt", currentDerived);
			blob("world.bin", currentWorld);
			if(sequence049 > 1)
			{
				const auto source = sequence049 - 1;
				const auto old = base / std::to_string(source);
				auto read = [](const std::filesystem::path & p)
				{
					const auto size = std::filesystem::file_size(p);
					if(!size || size > 64ULL * 1024 * 1024)
						throw std::runtime_error("049 live source size");
					std::vector<std::byte> data(static_cast<size_t>(size));
					std::ifstream in(p, std::ios::binary);
					in.exceptions(std::ios::badbit | std::ios::failbit);
					in.read(reinterpret_cast<char *>(data.data()), data.size());
					return data;
				};
				auto readText = [&](const std::filesystem::path & p)
				{
					const auto v = read(p);
					return std::string(reinterpret_cast<const char *>(v.data()), v.size());
				};
				int sourceRound = -1, sourceActive = -1;
				std::ifstream before(old / "before.txt");
				if(!(before >> sourceRound >> sourceActive) || sourceRound != currentRound
					|| readText(old / "accepted.txt") != "1\n")
					throw std::runtime_error("049 live source not same-round accepted");
				const auto targetBattle = read(old / "battle.bin");
				const auto targetUnits = read(old / "units.bin");
				const auto targetRng = read(old / "randomizer.bin");
				const auto targetProof = readText(old / "units.txt");
				const auto targetDerived = readText(std::filesystem::path(liveDir) / std::to_string(source) / "derived.txt");
				if(targetUnits == unitBytes || read(std::filesystem::path(liveDir) / std::to_string(source) / "world.bin") != currentWorld)
					throw std::runtime_error("049 live source not distinct or world changed");
				auto apply = [&](int rnd, int active, const std::vector<std::byte> & unitsData, const std::vector<std::byte> & rngData)
				{
					checkpoint049LoadLiveUnits(*live, rnd, active, unitsData);
					CMemorySerializer restoreRng(rngData);
					restoreRng.iser & *gameHandler->randomizer;
					if(!restoreRng.isFullyRead())
						throw std::runtime_error("049 live RNG trailing bytes");
				};
				auto verify = [&](const std::string & prefix, int active, const std::vector<std::byte> & expectedBattle,
					const std::vector<std::byte> & expectedUnits, const std::vector<std::byte> & expectedRng,
					const std::string & expectedProof, const std::string & expectedDerived)
				{
					std::string proof;
					const auto actualBattle = captureBattle();
					const auto actualUnits = checkpoint049SerializeUnits(*live, proof);
					const auto actualRng = captureRandomizer(*gameHandler->randomizer);
					const auto actualDerived = checkpoint049DerivedProof(*live);
					const bool identity = world.getBattle(battleID) == live && live == battle && live->getRound() == currentRound && live->getActiveStackID() == active;
					const bool worldMatch = world.saveToMemory() == currentWorld;
					const bool sameBattle = actualBattle == expectedBattle;
					const bool sameUnits = actualUnits == expectedUnits;
					const bool sameRng = actualRng == expectedRng;
					const bool sameProof = proof == expectedProof;
					const bool sameDerived = actualDerived == expectedDerived;
					const auto receipt = prefix + ".txt";
					std::ostringstream out;
					out << "identity=" << identity << " world=" << worldMatch << " battle=" << sameBattle
						<< " units=" << sameUnits << " rng=" << sameRng << " proof=" << sameProof << " derived=" << sameDerived << "\n";
					text(receipt.c_str(), out.str());
					blob((prefix + "-battle.bin").c_str(), actualBattle);
					blob((prefix + "-units.bin").c_str(), actualUnits);
					blob((prefix + "-randomizer.bin").c_str(), actualRng);
					if(!(identity && worldMatch && sameBattle && sameUnits && sameRng && sameProof && sameDerived))
						throw std::runtime_error("049 live state mismatch " + prefix);
				};
				// Reject differences in static battle serialization before touching units/RNG.
				// Only the active-stack field may differ in this restricted same-round probe.
				live->activeStack = sourceActive;
				bool compatible = false;
				try { compatible = captureBattle() == targetBattle; }
				catch(...) { live->activeStack = currentActive; throw; }
				live->activeStack = currentActive;
				if(!compatible)
					throw std::runtime_error("049 live static state differs; requires broader restore");
				try
				{
					apply(sourceRound, sourceActive, targetUnits, targetRng);
					verify("rewound", sourceActive, targetBattle, targetUnits, targetRng, targetProof, targetDerived);
				}
				catch(...)
				{
					apply(currentRound, currentActive, unitBytes, rngBytes);
					verify("recovered", currentActive, battleBytes, unitBytes, rngBytes, unitProof, currentDerived);
					throw;
				}
				apply(currentRound, currentActive, unitBytes, rngBytes);
				verify("returned", currentActive, battleBytes, unitBytes, rngBytes, unitProof, currentDerived);
				text("receipt.txt", "LIVE_MATCH " + std::to_string(source) + " " + std::to_string(sequence049) + "\n");
			}
		}
'''
LIB=r'''
// Fixed topology only: decode and validate all unit states before mutating any.
DLL_LINKAGE void checkpoint049LoadLiveUnits(BattleInfo & battle, int round, int active, const std::vector<std::byte> & bytes)
{
	if(battle.getRound() != round || battle.getTacticDist() != 0)
		throw std::runtime_error("049 live round/tactics unsupported");
	CMemorySerializer reader(bytes);
	std::vector<std::pair<uint32_t, JsonNode>> states;
	reader.iser & states;
	if(!reader.isFullyRead() || states.size() != battle.stacks.size())
		throw std::runtime_error("049 live unit coverage");
	bool foundActive = false;
	for(size_t i=0; i<states.size(); ++i)
	{
		const auto & unit = battle.stacks.at(i);
		if(unit->unitId() != states[i].first)
			throw std::runtime_error("049 live unit identity");
		auto detached = unit->acquireState();
		detached->load(states[i].second);
		if(!(detached->save() == states[i].second))
			throw std::runtime_error("049 live unit decode");
		if(unit->unitId() == active && detached->alive()) foundActive = true;
	}
	if(!foundActive)
		throw std::runtime_error("049 live active unit invalid");
	for(size_t i=0; i<states.size(); ++i)
		battle.stacks.at(i)->load(states[i].second);
	battle.activeStack = active;
	battle.nodeHasChanged();
}
'''
def patch_server(s):
    if s.count(ANCHOR)!=1 or 'VCMI_LIVE049_DIR' in s:
        raise ValueError('live capture anchor')
    anchor='DLL_LINKAGE std::string checkpoint049DerivedProof(const BattleInfo & battle);'
    if s.count(anchor)!=1:
        raise ValueError('live declaration anchor')
    return '#include <sstream>\n'+s.replace(anchor,anchor+'\n'+DECL,1).replace(ANCHOR,ANCHOR+SERVER,1)
def patch_library(s):
    if 'checkpoint049SerializeUnits' not in s or 'checkpoint049LoadLiveUnits' in s:
        raise ValueError('live library anchor')
    return s+'\n'+LIB
def main():
    p=argparse.ArgumentParser();p.add_argument('stage',type=Path);a=p.parse_args()
    outputs=[(a.stage/'server/battles/BattleProcessor.cpp',patch_server),(a.stage/'lib/battle/BattleInfo.cpp',patch_library)]
    modified=[(path,fn(path.read_text())) for path,fn in outputs]
    for path,s in modified:path.write_text(s)
if __name__=='__main__':main()
