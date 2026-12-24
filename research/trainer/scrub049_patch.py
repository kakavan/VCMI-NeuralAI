#!/usr/bin/env python3
"""R29: indexed human-decision history and wheel navigation, preview only."""
import argparse
from pathlib import Path
from wheel049_patch import DISPATCH, BLOCKED
LIMIT=19
ROUTE=(18,5,1,12,8,19)
def once(s,a,b):
    if s.count(a)!=1:raise ValueError('scrub anchor: '+a)
    return s.replace(a,b,1)
LOOP=r'''
			history.push_back(current);
			if(history.size()!=prompt || history.front().identity!=live)
				throw std::runtime_error("049 scrub history identity");
			refresh(current, "history-" + std::to_string(prompt));
			if(prompt < 19)
			{
				battleInt->stackActivated(stack);
			}
			else
			{
				auto apply = [&](const PreviewState & wanted)
				{
					checkpoint049ApplyViewRound(*live, wanted.round, wanted.actor, wanted.units, wanted.bonuses);
				};
				const bool manual = std::getenv("VCMI_SCRUB049_MANUAL") != nullptr;
				const std::vector<unsigned> route{18,5,1,12,8,19};
				unsigned cursor = 19, serial = 0;
				bool visitedOlder = false;
				std::string visits;
				try
				{
					logGlobal->info("SCRUB049_READY: 19 positions. Wheel down = older; up = newer. Return to position 19 to resume.");
					const auto deadline = std::chrono::steady_clock::now() + std::chrono::seconds(120);
					do
					{
						if(serial >= 64) throw std::runtime_error("049 scrub navigation limit");
						unsigned next = cursor;
						if(manual)
						{
							write("wheel-phase.txt", std::to_string(serial+1)+"\n");
							int direction = 0;
							{
								auto unlockInterface = vstd::makeUnlockGuard(ENGINE->interfaceMutex);
								while(std::chrono::steady_clock::now() < deadline)
								{
									std::ifstream event(base + "/wheel-" + std::to_string(serial+1) + ".txt");
									if(event >> direction && (direction == -1 || direction == 1)) break;
									direction = 0;
									std::this_thread::sleep_for(std::chrono::milliseconds(20));
								}
							}
							write("wheel-phase.txt","busy\n");
							if(!direction) throw std::runtime_error("049 scrub input timeout");
							next = static_cast<unsigned>(std::max(1,std::min(19,static_cast<int>(cursor)+direction)));
						}
						else
							next = route.at(serial);
						++serial;
						const auto & wanted = history.at(next-1);
						apply(wanted);
						const auto label = "visit-" + std::to_string(serial);
						refresh(wanted,label);
						render(serial);
						verify(wanted);
						write(label+"-render.txt","RENDERED "+std::to_string(serial)+"\n");
						visits += std::to_string(serial)+" "+std::to_string(cursor)+" "+std::to_string(next)+"\n";
						write("visits.txt",visits);
						cursor = next;
						visitedOlder = visitedOlder || cursor < 19;
						logGlobal->info("SCRUB049_POSITION %d / 19",static_cast<int>(cursor));
					}
					while(manual ? (cursor != 19 || !visitedOlder) : serial < route.size());
					verify(current);
					battleInt->stackActivated(stack);
					verify(current);
					write("wheel-phase.txt","done\n");
					write("receipt.txt","SCRUB049_MATCH 19\n");
					history.clear();
				}
				catch(...)
				{
					write("wheel-phase.txt","failed\n");
					apply(current);
					refresh(current,"recovered");
					battleInt->stackActivated(stack);
					throw;
				}
			}
'''
DISPATCH_HOOK=r'''
	if(std::getenv("VCMI_SCRUB049_MANUAL"))
	{
		if(const auto * folder = std::getenv("VCMI_PREVIEW049_DIR"))
		{
			const std::string base(folder);
			std::ifstream armed(base+"/wheel-phase.txt");
			unsigned serial=0;
			if(armed >> serial && serial>=1 && serial<=64 && distance.y
				&& ENGINE->windows().topWindow<BattleWindow>())
			{
				const auto path=base+"/wheel-"+std::to_string(serial)+".txt";
				std::ifstream previous(path);
				if(!previous.good())
				{
					std::ofstream out(path);
					out.exceptions(std::ios::badbit | std::ios::failbit);
					out << (distance.y<0 ? -1 : 1) << std::endl;
				}
			}
			return;
		}
	}
'''
def patch_client(s):
    if 'SCRUB049_READY' in s:raise ValueError('already patched')
    s=once(s,'if(++prompt == 5 || prompt == 19)','if(++prompt <= 19)')
    s=once(s,'live->getRound() != (prompt == 5 ? 1 : 3)','live->getRound() < 1')
    s=once(s,'static std::optional<PreviewState> first;','static std::vector<PreviewState> history;')
    s=once(s,'\n\t\t\tconst auto * marksmen = live->battleGetStackByID(1, false);\n\t\t\tif(!marksmen || marksmen->alive() != (prompt == 5))\n\t\t\t\tthrow std::runtime_error("049 expected marksmen death boundary");','')
    start=s.index('\t\t\tif(prompt == 5)')
    tail='\t\t\t\tfirst.reset();\n\t\t\t}'
    end=s.index(tail,start)+len(tail)
    s=s[:start]+LOOP.rstrip('\n')+s[end:]
    return '#include <algorithm>\n'+s
def patch_engine(s):
    return once(s,'requested > 2','requested > 64')
def patch_dispatch(s):
    if 'VCMI_SCRUB049_MANUAL' in s:raise ValueError('already patched')
    s=once(s,DISPATCH,DISPATCH+DISPATCH_HOOK)
    for name in BLOCKED:
        a=name+'\n{'
        s=once(s,a,a+'\n\tif(std::getenv("VCMI_SCRUB049_MANUAL") && std::getenv("VCMI_PREVIEW049_DIR")) return;\n')
    return once(s,'#include "StdInc.h"','#include "StdInc.h"\n#include <cstdlib>\n#include <fstream>\n#include "../battle/BattleWindow.h"')
def main():
    p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('stage',type=Path);a=p.parse_args()
    pairs={'client/CPlayerInterface.cpp':patch_client,'client/GameEngine.cpp':patch_engine}
    outputs={a.stage/path:fn((a.stage/path).read_text()) for path,fn in pairs.items()}
    path='client/gui/EventDispatcher.cpp'
    outputs[a.stage/path]=patch_dispatch((a.source/path).read_text())
    for path,s in outputs.items():
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(s)
if __name__=='__main__':main()
