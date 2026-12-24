#!/usr/bin/env python3
"""R22: same-round bonus/dead-unit roundtrip in an isolated historical world."""
import argparse
from pathlib import Path
ANCHOR='\t\twriteBlob("randomizer.bin", rngBytes);'
DECL='DLL_LINKAGE std::string checkpoint049DerivedProof(const BattleInfo & battle);'
NEW_DECL='DLL_LINKAGE void checkpoint049BonusProbe(CGameState &, const BattleInfo &, const std::string &, const std::string &, const std::function<void(const char *)> &);'
SERVER=r'''
		if(const auto * out = std::getenv("VCMI_BONUS049_DIR"); out && sequence049 == 1)
		{
			const auto * source = std::getenv("VCMI_BONUS049_SOURCE");
			if(!source) throw std::runtime_error("049 missing historical source");
			auto inspect = [&](const char * stage)
			{
				std::string proof;
				if(captureBattle() != battleBytes || checkpoint049SerializeUnits(*battle, proof) != unitBytes
					|| proof != unitProof || captureRandomizer(*gameHandler->randomizer) != rngBytes)
					throw std::runtime_error(std::string("049 real battle changed: ") + stage);
			};
			checkpoint049BonusProbe(gameHandler->gameInfo().gameState(), *battle, source, out, inspect);
			inspect("after_bonus_probe");
		}
'''
LIB=r'''
namespace
{
using Bytes049 = std::vector<std::byte>;
struct Root049
{
	Bytes049 battle, units, rng;
	std::string proof;
};
Bytes049 read049(const std::filesystem::path & path)
{
	const auto n = std::filesystem::file_size(path);
	if(!n || n > 64ULL * 1024 * 1024) throw std::runtime_error("049 historical file size");
	Bytes049 data(static_cast<size_t>(n));
	std::ifstream in(path, std::ios::binary);
	in.exceptions(std::ios::badbit | std::ios::failbit);
	in.read(reinterpret_cast<char *>(data.data()), data.size());
	return data;
}
Root049 root049(const std::filesystem::path & path)
{
	auto proof = read049(path / "units.txt");
	return {read049(path / "battle.bin"), read049(path / "units.bin"), read049(path / "randomizer.bin"),
		std::string(reinterpret_cast<const char *>(proof.data()), proof.size())};
}
Bytes049 node049(const CBonusSystemNode & node)
{
	CMemorySerializer mem;
	mem.oser & node;
	return mem.extractBuffer();
}
Bytes049 rng049(GameRandomizer & rng)
{
	CMemorySerializer mem;
	mem.oser & rng;
	return mem.extractBuffer();
}
// Only local, simple bonus lists may be changed. Preserve attached nodes and
// their inheritance relationships; do not deserialize into a live bonus tree.
unsigned copyBonuses049(CBonusSystemNode & dst, const CBonusSystemNode & src)
{
	if(node049(dst) == node049(src)) return 0;
	if(dst.getNodeType() != src.getNodeType()) throw std::runtime_error("049 node type differs");
	std::vector<std::shared_ptr<Bonus>> old, replacement;
	for(const auto & b : dst.getExportedBonusList())
	{
		if(b->propagator || b->limiter || b->updater) throw std::runtime_error("049 complex old bonus");
		old.push_back(b);
	}
	for(const auto & b : src.getExportedBonusList())
	{
		if(b->propagator || b->limiter || b->updater) throw std::runtime_error("049 complex target bonus");
		replacement.push_back(std::make_shared<Bonus>(*b));
	}
	for(const auto & b : old) dst.removeBonus(b);
	for(const auto & b : replacement) dst.addNewBonus(b);
	dst.nodeHasChanged();
	if(node049(dst) != node049(src)) throw std::runtime_error("049 local bonus bytes differ");
	return 1;
}
void store049(const std::filesystem::path & path, const Bytes049 & bytes)
{
	std::ofstream out(path, std::ios::binary);
	out.exceptions(std::ios::badbit | std::ios::failbit);
	out.write(reinterpret_cast<const char *>(bytes.data()), bytes.size());
	out.close();
}
}
DLL_LINKAGE void checkpoint049BonusProbe(CGameState & world, const BattleInfo & real,
	const std::string & sourceDir, const std::string & outputDir,
	const std::function<void(const char *)> & inspect)
{
	const std::filesystem::path source(sourceDir), output(outputDir);
	const auto worldBytes = read049(source / "1" / "world.bin");
	if(world.saveToMemory() != worldBytes) throw std::runtime_error("049 historical world differs at opening");
	const auto opening = root049(source / "1");
	std::string proof;
	if(checkpoint049SerializeBattle(real) != opening.battle || checkpoint049SerializeUnits(real, proof) != opening.units || proof != opening.proof)
		throw std::runtime_error("049 historical opening differs");
	for(const auto & pair : std::vector<std::pair<unsigned,unsigned>>{{5,1},{13,11},{15,13}})
	{
		const auto folder = output / (std::to_string(pair.first) + "-" + std::to_string(pair.second));
		if(!std::filesystem::create_directory(folder)) throw std::runtime_error("049 output collision");
		auto mark = [&](const std::string & line)
		{
			std::ofstream out(folder / "stages.txt", std::ios::app);
			out.exceptions(std::ios::badbit | std::ios::failbit);
			out << line << std::endl;
		};
		const auto current = root049(source / std::to_string(pair.first));
		const auto target = root049(source / std::to_string(pair.second));
		mark("decode_current");
		checkpoint049TimelineShadow(world, real, current.battle, current.units, inspect, &worldBytes,
			current.proof, "", current.rng, [&](CGameState & sandbox, GameRandomizer & sandboxRng)
			{
				auto * dst = sandbox.getBattle(real.getBattleID());
				if(!dst || dst == &real || dst->getRound() != 1) throw std::runtime_error("049 sandbox identity");
				const auto * identity = dst;
				const auto currentDerived = checkpoint049DerivedProof(*dst);
				mark("decode_target");
				checkpoint049TimelineShadow(world, real, target.battle, target.units, inspect, &worldBytes,
					target.proof, "", target.rng, [&](CGameState & historical, GameRandomizer & historicalRng)
					{
						const auto * src = historical.getBattle(real.getBattleID());
						if(!src || src == dst || src == &real || src->getRound() != dst->getRound()
							|| src->stacks.size() != dst->stacks.size() || src->stacks.size() != 14)
							throw std::runtime_error("049 target identity or topology");
						const auto targetDerived = checkpoint049DerivedProof(*src);
						const int actor = dst->getActiveStackID();
						// Save original local bonus copies before changing sandbox.
						std::vector<std::vector<std::shared_ptr<Bonus>>> saved;
						auto save = [&](const CBonusSystemNode & node)
						{
							std::vector<std::shared_ptr<Bonus>> v;
							for(const auto & b : node.getExportedBonusList()) v.push_back(std::make_shared<Bonus>(*b));
							saved.push_back(std::move(v));
						};
						save(*dst);
						for(const auto & u : dst->stacks) save(*u);
						std::vector<bool> changed;
						mark("apply_target_bonuses");
						changed.push_back(copyBonuses049(*dst,*src)!=0);
						for(size_t i=0;i<dst->stacks.size();++i)
						{
							if(dst->stacks[i]->unitId()!=src->stacks[i]->unitId()
								|| dst->stacks[i]->unitType()!=src->stacks[i]->unitType()
								|| dst->stacks[i]->unitSide()!=src->stacks[i]->unitSide())
								throw std::runtime_error("049 unit identity mismatch");
							changed.push_back(copyBonuses049(*dst->stacks[i],*src->stacks[i])!=0);
						}
						auto apply = [&](const Root049 & state, int active)
						{
							checkpoint049LoadLiveUnits(*dst,1,active,state.units);
							CMemorySerializer reader(state.rng);
							reader.iser & sandboxRng;
							if(!reader.isFullyRead()) throw std::runtime_error("049 sandbox RNG trailing bytes");
						};
						auto verify = [&](const std::string & tag, const Root049 & state, const std::string & derived)
						{
							std::string observed;
							const auto b = checkpoint049SerializeBattle(*dst);
							const auto u = checkpoint049SerializeUnits(*dst,observed);
							const auto rng = rng049(sandboxRng);
							store049(folder/(tag+"-battle.bin"),b);
							store049(folder/(tag+"-units.bin"),u);
							store049(folder/(tag+"-randomizer.bin"),rng);
							const bool same = sandbox.getBattle(real.getBattleID())==identity
								&& b==state.battle && u==state.units && rng==state.rng && observed==state.proof
								&& checkpoint049DerivedProof(*dst)==derived;
							mark(tag + (same?" MATCH":" MISMATCH"));
							if(!same) throw std::runtime_error("049 "+tag+" state mismatch");
							inspect(tag.c_str());
						};
						apply(target,src->getActiveStackID());
						verify("rewound",target,targetDerived);
						if(checkpoint049SerializeBattle(*src)!=target.battle || rng049(historicalRng)!=target.rng)
							throw std::runtime_error("049 historical target changed");
						auto restore = [&](CBonusSystemNode & node,size_t i)
						{
							if(!changed.at(i)) return;
							std::vector<std::shared_ptr<Bonus>> before;
							for(const auto & b : node.getExportedBonusList()) before.push_back(b);
							for(const auto & b : before) node.removeBonus(b);
							for(const auto & b : saved.at(i)) node.addNewBonus(b);
							node.nodeHasChanged();
						};
						restore(*dst,0);
						for(size_t i=0;i<dst->stacks.size();++i) restore(*dst->stacks[i],i+1);
						apply(current,actor);
						verify("returned",current,currentDerived);
						const auto count=std::count(changed.begin(),changed.end(),true);
						mark("changed_bonus_nodes "+std::to_string(count));
						mark("PASS");
					});
			});
		inspect("pair_destroyed");
	}
}
'''
def once(s,a,b):
    if s.count(a)!=1:raise ValueError('bonus patch anchor: '+a)
    return s.replace(a,b,1)
def patch_server(s):
    if 'VCMI_BONUS049_DIR' in s:raise ValueError('already patched')
    return once(once(s,DECL,DECL+'\n'+NEW_DECL),ANCHOR,ANCHOR+SERVER)
def patch_library(s):
    if 'checkpoint049BonusProbe' in s:raise ValueError('already patched')
    # Separate clone for historical states without a previously captured derived
    # proof. Original R12 exact derived-state comparisons remain unchanged.
    start=s.index('DLL_LINKAGE std::vector<std::byte> checkpoint049VerifyShadow(')
    end=s.index('\n}\n',s.index('\treturn worldBytes;',start))+3
    clone=s[start:end].replace('DLL_LINKAGE std::vector<std::byte> checkpoint049VerifyShadow(','static std::vector<std::byte> checkpoint049TimelineShadow(',1)
    clone=once(clone,'if(checkpoint049DerivedProof(*copy) != expectedDerived)\n\t\tthrow std::runtime_error("049 shadow derived stats mismatch");','(void)expectedDerived;\n\t(void)checkpoint049DerivedProof(*copy);')
    return '#include <filesystem>\n#include <fstream>\n#include <algorithm>\n'+s+'\n'+clone+'\n'+LIB
def main():
    p=argparse.ArgumentParser();p.add_argument('stage',type=Path);a=p.parse_args()
    pairs=[(a.stage/'server/battles/BattleProcessor.cpp',patch_server),(a.stage/'lib/battle/BattleInfo.cpp',patch_library)]
    outputs=[(p,fn(p.read_text())) for p,fn in pairs]
    for p,s in outputs:p.write_text(s)
if __name__=='__main__':main()
