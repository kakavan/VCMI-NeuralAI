#!/usr/bin/env python3
"""Restricted native client preview; server never receives a preview action."""
import argparse
from pathlib import Path
CLIENT='\tif(const auto * replay = std::getenv("VCMI_REPLAY042_HUMAN"))'
ENGINE='\twindows().onFrameRendered();'
DECL='\tvoid stackReset(const CStack * stack);'
HEADERS='#include <cstdlib>\n#include <fstream>\n#include <chrono>\n#include <thread>\n'
CLIENT_HEADERS=r'''
#include "battle/BattleStacksController.h"
#include "../lib/battle/BattleInfo.h"
DLL_LINKAGE std::vector<std::byte> checkpoint049SerializeUnits(const BattleInfo &, std::string &);
DLL_LINKAGE void checkpoint049LoadLiveUnits(BattleInfo &, int, int, const std::vector<std::byte> &);
'''
CLIENT_HOOK=r'''
	if(const auto * folder = std::getenv("VCMI_PREVIEW049_DIR"))
	{
		if(!std::getenv("VCMI_REPLAY042_HUMAN"))
			throw std::runtime_error("049 preview requires replay");
		static unsigned prompt = 0;
		if(++prompt <= 2)
		{
			battleInt->stackActivated(stack);
			const auto callback = cb->getBattle(battleID);
			auto * live = const_cast<BattleInfo *>(dynamic_cast<const BattleInfo *>(callback->getBattle()));
			if(!live || live->getActiveStackID() != stack->unitId() || live->getRound() != 1
				|| live->getTacticDist() != 0 || live->stacks.size() != 14)
				throw std::runtime_error("049 client preview scope");
			const std::string base(folder);
			auto write = [&](const std::string & name, const std::string & value)
			{
				std::ofstream out(base + "/" + name);
				out.exceptions(std::ios::badbit | std::ios::failbit);
				out << value;
				out.close();
			};
			struct PreviewState
			{
				BattleInfo * identity;
				int actor;
				std::vector<std::byte> units;
				std::string proof;
				std::map<int, bool> facing;
			};
			auto capture = [&]()
			{
				PreviewState result{};
				result.identity = live;
				result.actor = live->getActiveStackID();
				result.units = checkpoint049SerializeUnits(*live, result.proof);
				for(const auto & unit : live->stacks)
				{
					if(!unit->alive())
						throw std::runtime_error("049 preview requires living stacks");
					result.facing.emplace(unit->unitId(), battleInt->stacksController->facingRight(unit.get()));
				}
				return result;
			};
			static std::optional<PreviewState> first;
			const auto current = capture();
			auto verify = [&](const PreviewState & wanted)
			{
				const auto actual = capture();
				if(actual.identity != wanted.identity || actual.actor != wanted.actor
					|| actual.units != wanted.units || actual.proof != wanted.proof || actual.facing != wanted.facing)
					throw std::runtime_error("049 client preview state differs");
			};
			auto refresh = [&](const PreviewState & wanted, const std::string & label)
			{
				const auto actor = live->battleGetStackByID(wanted.actor);
				if(!actor || actor->unitSide() != stack->unitSide())
					throw std::runtime_error("049 preview actor side");
				const auto visual = battleInt->stacksController->checkpoint049Refresh(actor, wanted.facing);
				battleInt->windowObject->updateQueue();
				battleInt->redrawBattlefield();
				// Input is blocked before the interface lock is released for rendering.
				battleInt->windowObject->blockUI(true);
				verify(wanted);
				write(label + "-units.txt", wanted.proof);
				write(label + "-visual.txt", visual);
				write(label + "-active.txt", std::to_string(wanted.actor) + "\n");
			};
			auto render = [&](unsigned serial)
			{
				write("request", std::to_string(serial) + "\n");
				bool ready = false;
				{
					auto unlockInterface = vstd::makeUnlockGuard(ENGINE->interfaceMutex);
					const auto deadline = std::chrono::steady_clock::now() + std::chrono::seconds(15);
					while(std::chrono::steady_clock::now() < deadline)
					{
						std::ifstream in(base + "/done");
						unsigned done = 0;
						if(in >> done && done == serial)
						{
							ready = true;
							break;
						}
						std::this_thread::sleep_for(std::chrono::milliseconds(10));
					}
				}
				if(!ready) throw std::runtime_error("049 preview render timeout");
			};
			if(prompt == 1)
			{
				first = current;
				refresh(current, "source");
				battleInt->stackActivated(stack);
			}
			else
			{
				if(!first || first->identity != live || first->units == current.units || first->actor == current.actor)
					throw std::runtime_error("049 preview source identity");
				refresh(current, "current");
				auto apply = [&](const PreviewState & wanted)
				{
					checkpoint049LoadLiveUnits(*live, 1, wanted.actor, wanted.units);
				};
				try
				{
					apply(*first);
					refresh(*first, "rewound");
					render(1);
					verify(*first);
					write("rewound-render.txt", "RENDERED 1\n");
					apply(current);
					refresh(current, "returned");
					render(2);
					verify(current);
					write("returned-render.txt", "RENDERED 2\n");
					battleInt->stackActivated(stack);
					verify(current);
				}
				catch(...)
				{
					apply(current);
					refresh(current, "recovered");
					battleInt->stackActivated(stack);
					throw;
				}
				write("receipt.txt", "CLIENT_PREVIEW_MATCH 1 3\n");
				first.reset();
			}
		}
	}
'''
ENGINE_HOOK=r'''
	if(const auto * folder = std::getenv("VCMI_PREVIEW049_DIR"))
	{
		const std::string base(folder);
		unsigned requested = 0;
		std::ifstream request(base + "/request");
		static unsigned rendered = 0;
		if(request >> requested && requested != rendered)
		{
			if(requested != rendered + 1 || requested > 2 || !windows().topWindow<BattleWindow>())
				throw std::runtime_error("049 preview render boundary");
			// This is after simpleRedraw and updateScreenTexture, under interfaceMutex.
			std::ofstream done(base + "/done", std::ios::trunc);
			done.exceptions(std::ios::badbit | std::ios::failbit);
			done << requested << std::endl;
			rendered = requested;
		}
	}
'''
METHOD=r'''
// Fixed topology/living units only: no resurrection, summons, or animation replay.
std::string BattleStacksController::checkpoint049Refresh(const CStack * active, const std::map<int, bool> & facing)
{
	if(!active || !currentAnimations.empty() || stackToActivate || !fadingStacks.empty())
		throw std::runtime_error("049 preview animation boundary");
	const auto stacks = owner.getBattle()->battleGetStacksIf([](const CStack *){ return true; });
	if(stacks.size() != 14 || facing.size() != stacks.size())
		throw std::runtime_error("049 preview stack inventory");
	for(const auto * unit : stacks)
	{
		const auto & anim = stackAnimation.at(unit->unitId());
		if(!unit->alive() || unit->initialPosition < 0 || anim->isMoving() || anim->isDeadOrDying())
			throw std::runtime_error("049 preview unsupported visual state");
	}
	displayedStackSnapshot.clear();
	stackAmountBoxHidden.clear();
	std::ostringstream out;
	for(const auto * unit : stacks)
	{
		const auto id = unit->unitId();
		stackFacingRight.at(id) = facing.at(id);
		const auto coords = getStackPositionAtHex(unit->getPosition(), unit);
		auto & anim = stackAnimation.at(id);
		anim->pos.x = coords.x;
		anim->pos.y = coords.y;
		out << id << " " << unit->getPosition().toInt() << " " << anim->pos.x << " " << anim->pos.y
			<< " " << getDisplayedStackAmount(unit) << " " << getDisplayedStackHealth(unit)
			<< " " << facingRight(unit) << "\n";
	}
	setActiveStack(active);
	return out.str();
}
'''
def once(s,a,z):
    if s.count(a)!=1 or 'VCMI_PREVIEW049_DIR' in s:raise ValueError('preview patch anchor: '+a)
    return s.replace(a,z,1)
def patch_client(s):
    return once(s,CLIENT,CLIENT_HOOK+CLIENT).replace('#include "CPlayerInterface.h"','#include "CPlayerInterface.h"\n'+HEADERS+CLIENT_HEADERS,1)
def patch_engine(s):
    return once(s,ENGINE,ENGINE_HOOK+'\n'+ENGINE).replace('#include "StdInc.h"','#include "StdInc.h"\n'+HEADERS+'#include "battle/BattleWindow.h"',1)
def patch_header(s):
    if 'checkpoint049Refresh' in s:raise ValueError('already patched')
    return once(s,DECL,DECL+'\n\tstd::string checkpoint049Refresh(const CStack * active, const std::map<int, bool> & facing);')
def patch_stacks(s):
    if 'checkpoint049Refresh' in s:raise ValueError('already patched')
    return s.replace('#include "StdInc.h"','#include "StdInc.h"\n#include <sstream>',1)+'\n'+METHOD
def main():
    p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('stage',type=Path);a=p.parse_args()
    client=a.stage/'client/CPlayerInterface.cpp'
    outputs={client:patch_client(client.read_text())}
    for path,fn in [('client/GameEngine.cpp',patch_engine),('client/battle/BattleStacksController.h',patch_header),('client/battle/BattleStacksController.cpp',patch_stacks)]:
        outputs[a.stage/path]=fn((a.source/path).read_text())
    for path,content in outputs.items():
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(content)
if __name__=='__main__':main()
