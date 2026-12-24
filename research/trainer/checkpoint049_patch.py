#!/usr/bin/env python3
"""049A1 capture-only checkpoint probe; never restore a live battle."""
import argparse
from pathlib import Path
FUNCTION='bool BattleProcessor::makePlayerBattleAction(const BattleID & battleID, PlayerColor player, const BattleAction &ba)\n{'
ACTION='\tbool result = actionsProcessor->makePlayerBattleAction(*battle, player, ba);'
CAPTURE=r'''
	std::filesystem::path checkpoint049;
	bool recordAction049 = false;
	// Only value-type BattleAction data (IDs and hexes), no live unit pointers.
	static std::map<unsigned, std::pair<PlayerColor, BattleAction>> recordedActions049;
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
	if(const auto * directory = std::getenv("VCMI_CHECKPOINT049_DIR"))
	{
		static unsigned sequence049 = 0;
		const std::filesystem::path base(directory);
		if(!std::filesystem::is_directory(base))
			throw std::runtime_error("049 checkpoint directory missing");
		checkpoint049 = base / std::to_string(++sequence049);
		recordAction049 = sequence049 == 1 || sequence049 == 17 || sequence049 == 32 || sequence049 == 33;
		if((recordAction049 || sequence049 == 2) && !recordedActions049.emplace(sequence049, std::make_pair(player, ba)).second)
			throw std::runtime_error("049 duplicate recorded action");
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
		writeBlob("battle.bin", battleBytes);
		writeBlob("units.bin", unitBytes);
		std::ofstream units(checkpoint049 / "units.txt");
		units.exceptions(std::ios::badbit | std::ios::failbit);
		units << unitProof;
		units.close();
		writeBlob("randomizer.bin", rngBytes);
		if(sequence049 == 1 || sequence049 == 17 || sequence049 == 32 || sequence049 == 33 || sequence049 == 72)
		{
			bool originalChanged = false;
			std::string stagePrefix;
			auto inspectOriginal = [&](const char * stage)
			{
				std::string proofNow;
				auto battleNow = captureBattle();
				auto unitsNow = checkpoint049SerializeUnits(*battle, proofNow);
				auto rngNow = captureRandomizer(*gameHandler->randomizer);
				const bool sameBattle = battleNow == battleBytes;
				const bool sameUnits = unitsNow == unitBytes;
				const bool sameProof = proofNow == unitProof;
				const bool sameRng = rngNow == rngBytes;
				std::ofstream stages(checkpoint049 / (stagePrefix + "shadow-stages.txt"), std::ios::app);
				stages.exceptions(std::ios::badbit | std::ios::failbit);
				stages << stage << " battle=" << sameBattle << " units=" << sameUnits
					<< " proof=" << sameProof << " rng=" << sameRng << "\n";
				stages.close();
				auto keepDifference = [&](const char * name, const std::vector<std::byte> & bytes)
				{
					const auto filename = stagePrefix + stage + "-" + name + ".bin";
					writeBlob(filename.c_str(), bytes);
				};
				if(!sameBattle) keepDifference("battle", battleNow);
				if(!sameUnits) keepDifference("units", unitsNow);
				if(!sameRng) keepDifference("randomizer", rngNow);
				if(!sameProof)
				{
					std::ofstream proofFile(checkpoint049 / (stagePrefix + stage + "-units.txt"));
					proofFile.exceptions(std::ios::badbit | std::ios::failbit);
					proofFile << proofNow;
					proofFile.close();
				}
				originalChanged |= !(sameBattle && sameUnits && sameProof && sameRng);
			};
			auto & world = gameHandler->gameInfo().gameState();
			const auto derived = checkpoint049DerivedProof(*battle);
			inspectOriginal("baseline");
			auto worldBytes = checkpoint049VerifyShadow(world, *battle, battleBytes, unitBytes, inspectOriginal,
				nullptr, unitProof, derived, rngBytes);
			inspectOriginal("after_destroy");
			if(originalChanged)
				throw std::runtime_error("049 original changed after shadow restore; inspect shadow-stages.txt");
			writeBlob("world.bin", worldBytes);
			std::ofstream shadow(checkpoint049 / "shadow.txt");
			shadow.exceptions(std::ios::badbit | std::ios::failbit);
			shadow << "SHADOW_MATCH\n";
			shadow.close();
			std::ofstream stats(checkpoint049 / "derived.txt");
			stats.exceptions(std::ios::badbit | std::ios::failbit);
			stats << derived;
			stats.close();
			// Restore OLD persisted captures, not another copy of the current root.
			std::vector<unsigned> sources;
			if(sequence049 == 17) sources = {1};
			if(sequence049 == 33) sources = {17};
			if(sequence049 == 72) sources = {32, 1, 33};
			for(auto source : sources)
			{
				const auto old = base / std::to_string(source);
				auto readBlob = [&](const char * name)
				{
					const auto path = old / name;
					const auto size = std::filesystem::file_size(path);
					if(size == 0 || size > 64ULL * 1024 * 1024)
						throw std::runtime_error("049 historical blob size");
					std::vector<std::byte> bytes(static_cast<size_t>(size));
					std::ifstream in(path, std::ios::binary);
					in.exceptions(std::ios::badbit | std::ios::failbit);
					in.read(reinterpret_cast<char *>(bytes.data()), static_cast<std::streamsize>(size));
					return bytes;
				};
				auto readText = [&](const char * name)
				{
					const auto bytes = readBlob(name);
					return std::string(reinterpret_cast<const char *>(bytes.data()), bytes.size());
				};
				if(readText("accepted.txt") != "1\n" || readText("shadow.txt") != "SHADOW_MATCH\n")
					throw std::runtime_error("049 historical source not approved");
				const auto oldWorld = readBlob("world.bin");
				const auto oldBattle = readBlob("battle.bin");
				const auto oldUnits = readBlob("units.bin");
				const auto oldRng = readBlob("randomizer.bin");
				if(oldUnits == unitBytes)
					throw std::runtime_error("049 historical state not distinct");
				// Repeat each alternative from a fresh reconstruction, never the
				// already modified shadow. Variant 0 retains the exact R10 control.
				for(unsigned variant = 0; variant < 3; ++variant)
				{
				const bool alternative = variant != 0;
				stagePrefix = alternative
					? "alternative-" + std::to_string(source) + "-" + std::to_string(variant) + "-"
					: "history-" + std::to_string(source) + "-";
				inspectOriginal("baseline");
				const auto & recorded = recordedActions049.at(source);
				auto executeHistorical = [&](CGameState & shadowWorld, GameRandomizer & restoredRng)
				{
					// Route existing server/lib training writers only on this thread.
					const auto shadowLog = (checkpoint049 / (stagePrefix + "actions.txt")).string();
					if(std::filesystem::exists(shadowLog))
						throw std::runtime_error("049 shadow action log already exists");
					Checkpoint049LogScope logScope(shadowLog.c_str());
					// No network connections, no packets sent to the actual game.
					Checkpoint049LocalServer localServer(shadowWorld);
					auto borrowedWorld = std::shared_ptr<CGameState>(&shadowWorld, [](CGameState *){});
					CGameHandler handler(localServer, borrowedWorld);
					CMemorySerializer savedRng;
					savedRng.oser & restoredRng;
					auto bytes = savedRng.extractBuffer();
					CMemorySerializer restoredReader(bytes);
					restoredReader.iser & *handler.randomizer;
					if(!restoredReader.isFullyRead() || captureRandomizer(*handler.randomizer) != oldRng)
						throw std::runtime_error("049 execution RNG mismatch");
					const auto * restoredBattle = handler.gameState().getBattle(battleID);
					if(!restoredBattle || restoredBattle == battle)
						throw std::runtime_error("049 execution battle identity");
					const auto * activeStack = restoredBattle->battleGetStackByID(recorded.second.stackNumber);
					if(!activeStack || activeStack->unitId() != restoredBattle->getActiveStackID())
						throw std::runtime_error("049 alternative active stack mismatch");
					const auto selected = alternative ? BattleAction::makeDefend(activeStack) : recorded.second;
					if(alternative && selected.toString() == recorded.second.toString())
						throw std::runtime_error("049 alternative identical to recorded action");
					if(!handler.battles->actionsProcessor->makePlayerBattleAction(*restoredBattle, recorded.first, selected))
						throw std::runtime_error("049 historical action rejected");
					if(handler.gameState().getBattle(battleID) != restoredBattle || localServer.applied == 0)
						throw std::runtime_error("049 execution unexpectedly ended battle or applied no packs");
					std::string postProof;
					auto postBattle = checkpoint049SerializeBattle(*restoredBattle);
					auto postUnits = checkpoint049SerializeUnits(*restoredBattle, postProof);
					auto postRng = captureRandomizer(*handler.randomizer);
					writeBlob((stagePrefix + "post-battle.bin").c_str(), postBattle);
					writeBlob((stagePrefix + "post-units.bin").c_str(), postUnits);
					writeBlob((stagePrefix + "post-randomizer.bin").c_str(), postRng);
					std::ofstream evidence(checkpoint049 / (stagePrefix + "execution.txt"));
					evidence.exceptions(std::ios::badbit | std::ios::failbit);
					const bool sameBattle = postBattle == readBlob("post-battle.bin");
					const bool sameUnits = postUnits == readBlob("post-units.bin");
					const bool sameRng = postRng == readBlob("post-randomizer.bin");
					evidence << "battle=" << sameBattle << " units=" << sameUnits << " rng=" << sameRng
						<< " packs=" << localServer.applied << "\n";
					evidence.close();
					if(!alternative)
					{
						if(!(sameBattle && sameUnits && sameRng))
							throw std::runtime_error("049 historical action result mismatch");
					}
					else if(sameUnits)
						throw std::runtime_error("049 alternative did not change unit state");
					inspectOriginal("after_shadow_resolution");
					// Extend the real action resolution into native turn/round flow.
					// This pilot uses only nonterminal, non-tactics field positions.
					if(restoredBattle->battleGetTacticDist() != 0
						|| restoredBattle->battleIsFinished()
						|| handler.battles->resultProcessor->battleIsEnding(*restoredBattle))
						throw std::runtime_error("049 unsupported terminal/tactics flow");
					const auto packsBeforeFlow = localServer.applied;
					handler.battles->flowProcessor->onActionMade(*restoredBattle, selected, true);
					if(handler.gameState().getBattle(battleID) != restoredBattle
						|| handler.battles->resultProcessor->battleIsEnding(*restoredBattle)
						|| localServer.applied <= packsBeforeFlow)
						throw std::runtime_error("049 flow missing next battle state");
					std::string nextProof;
					writeBlob((stagePrefix + "next-battle.bin").c_str(), checkpoint049SerializeBattle(*restoredBattle));
					writeBlob((stagePrefix + "next-units.bin").c_str(), checkpoint049SerializeUnits(*restoredBattle, nextProof));
					writeBlob((stagePrefix + "next-randomizer.bin").c_str(), captureRandomizer(*handler.randomizer));
					std::ofstream next(checkpoint049 / (stagePrefix + "next.txt"));
					next.exceptions(std::ios::badbit | std::ios::failbit);
					next << restoredBattle->getRound() << " " << restoredBattle->getActiveStackID()
						<< " " << (localServer.applied - packsBeforeFlow) << "\n";
					next.close();
					if(alternative)
					{
						// Continue the SAME shadow handler and randomizer. No reconstruction
						// inside this loop. In root 1 the original enemy attack is still
						// applicable after DEFEND instead of WAIT; the engine checks it.
						for(unsigned step = 2; step <= 4; ++step)
						{
							const auto sub = stagePrefix + "step-" + std::to_string(step) + "-";
							const auto * actor = restoredBattle->battleGetStackByID(restoredBattle->getActiveStackID());
							if(!actor || !actor->alive() || restoredBattle->battleGetTacticDist() != 0)
								throw std::runtime_error("049 continuation actor missing");
							const bool enemyAttack = source == 1 && step == 2;
							const auto chosen = enemyAttack ? recordedActions049.at(2).second : BattleAction::makeDefend(actor);
							const auto owner = restoredBattle->getSidePlayer(actor->unitSide());
							if(chosen.stackNumber != actor->unitId() || chosen.side != actor->unitSide()
								|| (enemyAttack && owner != recordedActions049.at(2).first))
								throw std::runtime_error("049 continuation actor mismatch");
							std::string beforeProof;
							writeBlob((sub + "before-battle.bin").c_str(), checkpoint049SerializeBattle(*restoredBattle));
							writeBlob((sub + "before-units.bin").c_str(), checkpoint049SerializeUnits(*restoredBattle, beforeProof));
							writeBlob((sub + "before-randomizer.bin").c_str(), captureRandomizer(*handler.randomizer));
							std::ofstream before(checkpoint049 / (sub + "before.txt"));
							before.exceptions(std::ios::badbit | std::ios::failbit);
							before << restoredBattle->getRound() << " " << actor->unitId() << "\n" << chosen.toString() << "\n" << beforeProof;
							before.close();
							const auto logPath = (checkpoint049 / (sub + "actions.txt")).string();
							if(std::filesystem::exists(logPath))
								throw std::runtime_error("049 continuation log already exists");
							Checkpoint049LogScope continuationLog(logPath.c_str());
							const auto countBefore = localServer.applied;
							if(!handler.battles->actionsProcessor->makePlayerBattleAction(*restoredBattle, owner, chosen))
								throw std::runtime_error("049 continuation rejected");
							if(handler.gameState().getBattle(battleID) != restoredBattle
								|| handler.battles->resultProcessor->battleIsEnding(*restoredBattle)
								|| localServer.applied <= countBefore)
								throw std::runtime_error("049 continuation terminal or missing packs");
							const auto beforeFlow = localServer.applied;
							std::string resolvedProof;
							writeBlob((sub + "post-battle.bin").c_str(), checkpoint049SerializeBattle(*restoredBattle));
							writeBlob((sub + "post-units.bin").c_str(), checkpoint049SerializeUnits(*restoredBattle, resolvedProof));
							writeBlob((sub + "post-randomizer.bin").c_str(), captureRandomizer(*handler.randomizer));
							handler.battles->flowProcessor->onActionMade(*restoredBattle, chosen, true);
							if(handler.gameState().getBattle(battleID) != restoredBattle
								|| handler.battles->resultProcessor->battleIsEnding(*restoredBattle)
								|| localServer.applied <= beforeFlow)
								throw std::runtime_error("049 continuation missing next decision");
							std::string continuedProof;
							writeBlob((sub + "next-battle.bin").c_str(), checkpoint049SerializeBattle(*restoredBattle));
							writeBlob((sub + "next-units.bin").c_str(), checkpoint049SerializeUnits(*restoredBattle, continuedProof));
							writeBlob((sub + "next-randomizer.bin").c_str(), captureRandomizer(*handler.randomizer));
							std::ofstream result(checkpoint049 / (sub + "next.txt"));
							result.exceptions(std::ios::badbit | std::ios::failbit);
							result << restoredBattle->getRound() << " " << restoredBattle->getActiveStackID()
								<< " " << (beforeFlow - countBefore) << " " << (localServer.applied - beforeFlow) << "\n";
							result.close();
							inspectOriginal(("after_continuation_" + std::to_string(step)).c_str());
						}
					}
				};
				const auto restoredWorld = checkpoint049VerifyShadow(world, *battle, oldBattle, oldUnits, inspectOriginal,
					&oldWorld, readText("units.txt"), readText("derived.txt"), oldRng, executeHistorical);
				inspectOriginal("after_destroy");
				if(originalChanged || restoredWorld != oldWorld)
					throw std::runtime_error("049 historical restore isolation mismatch");
				std::ofstream receipt(checkpoint049 / (stagePrefix + "receipt.txt"));
				receipt.exceptions(std::ios::badbit | std::ios::failbit);
				receipt << "HISTORY_MATCH " << source << " " << sequence049 << "\n";
				receipt.close();
				}
			}
		}
		std::ofstream meta(checkpoint049 / "before.txt");
		meta.exceptions(std::ios::badbit | std::ios::failbit);
		meta << battle->getRound() << " " << battle->getActiveStackID() << "\n" << ba.toString() << "\n";
		meta.close();
	}
'''
AFTER=r'''
	if(!checkpoint049.empty())
	{
		if(recordAction049)
		{
			if(!result || gameHandler->gameState().getBattle(battleID) != battle)
				throw std::runtime_error("049 original source action rejected or removed battle");
			std::string postProof;
			writeBlob("post-battle.bin", checkpoint049SerializeBattle(*battle));
			writeBlob("post-units.bin", checkpoint049SerializeUnits(*battle, postProof));
			CMemorySerializer postRng;
			postRng.oser & *gameHandler->randomizer;
			writeBlob("post-randomizer.bin", postRng.extractBuffer());
		}
		std::ofstream receipt(checkpoint049 / "accepted.txt");
		receipt.exceptions(std::ios::badbit | std::ios::failbit);
		receipt << (result ? 1 : 0) << "\n";
		receipt.close();
	}
'''
LOCAL_SERVER=r'''
DLL_LINKAGE const char * checkpoint049SetTrainingLog(const char * path);
namespace
{
class Checkpoint049LogScope final
{
	const char * previous;
public:
	explicit Checkpoint049LogScope(const char * path) : previous(checkpoint049SetTrainingLog(path)) {}
	~Checkpoint049LogScope() { checkpoint049SetTrainingLog(previous); }
	Checkpoint049LogScope(const Checkpoint049LogScope &) = delete;
	Checkpoint049LogScope & operator=(const Checkpoint049LogScope &) = delete;
};

class Checkpoint049LocalServer final : public IGameServer
{
	CGameState & world;
public:
	size_t applied = 0;
	explicit Checkpoint049LocalServer(CGameState & gs) : world(gs) {}
	void setState(EServerState) override { throw std::runtime_error("049 unexpected server transition"); }
	EServerState getState() const override { return EServerState::GAMEPLAY; }
	bool isPlayerHost(const PlayerColor &) const override { return false; }
	bool hasPlayerAt(PlayerColor, GameConnectionID) const override { return false; }
	bool hasBothPlayersAtSameConnection(PlayerColor, PlayerColor) const override { return false; }
	void applyPack(CPackForClient & pack) override { world.apply(pack); ++applied; }
	void sendPack(CPackForClient &, GameConnectionID) override { throw std::runtime_error("049 unexpected network send"); }
	bool canSaveGame() const override { return false; }
};
}
'''
def patch(source):
    if source.count(FUNCTION)!=1 or 'VCMI_CHECKPOINT049_DIR' in source:raise ValueError('function anchor mismatch')
    pos=source.index(FUNCTION)
    tail=source[pos:]
    if tail.count(ACTION)!=1:raise ValueError('action anchor mismatch')
    return ('#include <map>\n#include <functional>\n#include <cstdlib>\n#include <filesystem>\n#include <fstream>\n'
            '#include "../../lib/serializer/CMemorySerializer.h"\n'
            '#include "../../lib/callback/GameRandomizer.h"\n'
            '#include "../IGameServer.h"\n'
            +source[:pos]+'DLL_LINKAGE std::vector<std::byte> checkpoint049SerializeBattle(const BattleInfo & battle);\nDLL_LINKAGE std::vector<std::byte> checkpoint049SerializeUnits(const BattleInfo & battle, std::string & proof);\nDLL_LINKAGE std::string checkpoint049DerivedProof(const BattleInfo & battle);\nDLL_LINKAGE std::vector<std::byte> checkpoint049VerifyShadow(CGameState & world, const BattleInfo & battle, const std::vector<std::byte> & battleBytes, const std::vector<std::byte> & unitBytes, const std::function<void(const char *)> & inspectOriginal, const std::vector<std::byte> * historicalWorld, const std::string & expectedProof, const std::string & expectedDerived, const std::vector<std::byte> & rngBytes, const std::function<void(CGameState &, GameRandomizer &)> & execute = {});\n'
            +LOCAL_SERVER+'\n'+tail.replace(ACTION,CAPTURE+ACTION+AFTER,1))
LIB_ANCHOR='#include "BattleInfo.h"\n'
LIB_HEADERS=(
    '#include "../serializer/CMemorySerializer.h"\n'
    '#include "../bonuses/BonusParameters.h"\n'
    '#include "../bonuses/Propagators.h"\n'
    '#include "../bonuses/Updaters.h"\n'
    '#include "../CStack.h"\n'
    '#include "../json/JsonNode.h"\n'
    '#include <sstream>\n'
    '#include <cstdlib>\n'
    '#include <functional>\n'
    '#include "../gameState/CGameState.h"\n'
    '#include "../callback/GameRandomizer.h"\n'
)
LIB_CAPTURE=r'''
// Thread-scoped routing; the real log remains the default. No setenv/unsetenv.
namespace
{
thread_local const char * checkpoint049LogPath = nullptr;
}
DLL_LINKAGE const char * checkpoint049SetTrainingLog(const char * path)
{
	const auto * previous = checkpoint049LogPath;
	checkpoint049LogPath = path;
	return previous;
}
DLL_LINKAGE const char * checkpoint049TrainingLog()
{
	return checkpoint049LogPath ? checkpoint049LogPath : std::getenv("VCMI_TRAIN_LOG");
}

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

// Read potentially cache-changing stats only on detached unit states.
DLL_LINKAGE std::string checkpoint049DerivedProof(const BattleInfo & battle)
{
	std::ostringstream out;
	for(const auto & stack : battle.stacks)
	{
		const auto a = stack->acquireState();
		out << a->unitId() << " " << a->getCount() << " " << a->getPosition().toInt()
			<< " " << a->getAvailableHealth() << " " << a->getMaxHealth()
			<< " " << a->getInitiative() << " " << a->getMovementRange()
			<< " " << a->ableToRetaliate() << " " << a->canShoot()
			<< " " << a->getAttack(false) << " " << a->getDefense(false) << "\n";
	}
	return out.str();
}

// Compare a whole battle in a separately owned world. Never attach a
// temporary BattleInfo to the original armies.
DLL_LINKAGE std::vector<std::byte> checkpoint049VerifyShadow(CGameState & world, const BattleInfo & battle,
	const std::vector<std::byte> & battleBytes, const std::vector<std::byte> & unitBytes,
	const std::function<void(const char *)> & inspectOriginal,
	const std::vector<std::byte> * historicalWorld, const std::string & expectedProof,
	const std::string & expectedDerived, const std::vector<std::byte> & rngBytes,
	const std::function<void(CGameState &, GameRandomizer &)> & execute)
{
	auto worldBytes = historicalWorld ? *historicalWorld : world.saveToMemory();
	inspectOriginal("after_world_save");
	CGameState shadow;
	shadow.preInit(LIBRARY);
	inspectOriginal("after_world_construct");
	shadow.loadFromMemory(worldBytes, nullptr);
	// Bind restored randomizer to the historical world, never the live one.
	GameRandomizer shadowRng(shadow);
	CMemorySerializer rngReader(rngBytes);
	rngReader.iser & shadowRng;
	CMemorySerializer rngWriter;
	rngWriter.oser & shadowRng;
	if(!rngReader.isFullyRead() || rngWriter.extractBuffer() != rngBytes)
		throw std::runtime_error("049 shadow RNG mismatch");
	inspectOriginal("after_world_load");
	if(!shadow.currentBattles.empty())
		throw std::runtime_error("049 shadow already has battle");
	// Use original layout to construct this same-time shadow; verify the
	// independently decoded appended layout below.
	const auto originalLayout = battle.getLayout();
	auto restored = std::make_unique<BattleInfo>(&shadow, originalLayout);
	CMemorySerializer reader(battleBytes);
	reader.iser.cb = &shadow;
	reader.iser & *restored;
	inspectOriginal("after_battle_decode");
	BattleLayout decoded;
	for(auto side : {BattleSide::ATTACKER, BattleSide::DEFENDER})
	{
		for(auto & hex : decoded.units[side]) reader.iser & hex;
		for(auto & hex : decoded.warMachines[side]) reader.iser & hex;
		reader.iser & decoded.commanders[side];
	}
	reader.iser & decoded.tacticsAllowed;
	reader.iser & decoded.obstaclesAllowed;
	if(!reader.isFullyRead() || decoded.tacticsAllowed != originalLayout.tacticsAllowed
		|| decoded.obstaclesAllowed != originalLayout.obstaclesAllowed)
		throw std::runtime_error("049 battle layout mismatch");
	for(auto side : {BattleSide::ATTACKER, BattleSide::DEFENDER})
		if(decoded.units[side] != originalLayout.units[side]
			|| decoded.warMachines[side] != originalLayout.warMachines[side]
			|| decoded.commanders[side] != originalLayout.commanders[side])
			throw std::runtime_error("049 battle layout mismatch");
	if(restored->getSideArmy(BattleSide::ATTACKER) == battle.getSideArmy(BattleSide::ATTACKER)
		|| restored->getSideArmy(BattleSide::DEFENDER) == battle.getSideArmy(BattleSide::DEFENDER))
		throw std::runtime_error("049 shadow army alias");
	auto * copy = restored.get();
	shadow.currentBattles.push_back(std::move(restored));
	copy->localInit();
	inspectOriginal("after_local_init");
	CMemorySerializer unitsReader(unitBytes);
	std::vector<std::pair<uint32_t, JsonNode>> states;
	unitsReader.iser & states;
	if(!unitsReader.isFullyRead() || states.size() != copy->stacks.size())
		throw std::runtime_error("049 shadow unit coverage");
	for(size_t i=0; i<states.size(); ++i)
	{
		auto & unit = copy->stacks.at(i);
		if(unit->unitId() != states[i].first)
			throw std::runtime_error("049 shadow unit ID");
		unit->load(states[i].second);
	}
	inspectOriginal("after_unit_load");
	std::string proof;
	if(checkpoint049SerializeBattle(*copy) != battleBytes
		|| checkpoint049SerializeUnits(*copy, proof) != unitBytes
		|| proof != expectedProof)
		throw std::runtime_error("049 reconstructed battle mismatch");
	if(checkpoint049DerivedProof(*copy) != expectedDerived)
		throw std::runtime_error("049 shadow derived stats mismatch");
	inspectOriginal("after_derived_checks");
	if(checkpoint049SerializeBattle(*copy) != battleBytes
		|| checkpoint049SerializeUnits(*copy, proof) != unitBytes
		|| proof != expectedProof)
		throw std::runtime_error("049 shadow changed during detached stat checks");
	CMemorySerializer rngAfter;
	rngAfter.oser & shadowRng;
	if(rngAfter.extractBuffer() != rngBytes)
		throw std::runtime_error("049 shadow RNG changed during inspection");
	if(execute)
	{
		execute(shadow, shadowRng);
		inspectOriginal("after_shadow_action");
	}
	inspectOriginal("before_destroy");
	return worldBytes;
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
