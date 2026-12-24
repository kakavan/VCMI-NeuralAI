#!/usr/bin/env python3
"""R17: two wheel-controlled native preview transitions, never a server action."""
import argparse
from pathlib import Path
TRY='\t\t\t\ttry\n\t\t\t\t{\n\t\t\t\t\tapply(*first);'
RETURN='\t\t\t\t\tapply(current);\n\t\t\t\t\trefresh(current, "returned");'
CATCH='\t\t\t\t\tapply(current);\n\t\t\t\t\trefresh(current, "recovered");'
DISPATCH='void EventDispatcher::dispatchMouseScrolled(const Point & distance, const Point & position)\n{\n'
WAIT=r'''
				auto awaitWheel = [&](const std::string & phase, int direction)
				{
					write("wheel-phase.txt", phase + "\n");
					bool ready = false;
					{
						auto unlockInterface = vstd::makeUnlockGuard(ENGINE->interfaceMutex);
						const auto deadline = std::chrono::steady_clock::now() + std::chrono::seconds(60);
						while(std::chrono::steady_clock::now() < deadline)
						{
							std::ifstream event(base + "/wheel-" + phase + ".txt");
							int distance = 0;
							if(event >> distance && ((direction < 0 && distance < 0) || (direction > 0 && distance > 0)))
							{
								ready = true;
								break;
							}
							std::this_thread::sleep_for(std::chrono::milliseconds(20));
						}
					}
					write("wheel-phase.txt", "busy\n");
					if(!ready) throw std::runtime_error("049 wheel input timeout: " + phase);
				};
'''
HOOK=r'''
	if(std::getenv("VCMI_WHEEL049_TEST"))
	{
		if(const auto * folder = std::getenv("VCMI_PREVIEW049_DIR"))
		{
			const std::string base(folder);
			std::ifstream armed(base + "/wheel-phase.txt");
			std::string phase;
			if(armed >> phase && ENGINE->windows().topWindow<BattleWindow>()
				&& ((phase == "down" && distance.y < 0) || (phase == "up" && distance.y > 0)))
			{
				const auto path = base + "/wheel-" + phase + ".txt";
				std::ifstream previous(path);
				if(!previous.good())
				{
					std::ofstream out(path);
					out.exceptions(std::ios::badbit | std::ios::failbit);
					out << distance.y << std::endl;
				}
			}
			return; // Never forward scroll to other widgets in this test.
		}
	}
'''
BLOCK='\n\tif(std::getenv("VCMI_WHEEL049_TEST") && std::getenv("VCMI_PREVIEW049_DIR")) return;\n'
BLOCKED=(
'void EventDispatcher::dispatchMouseDoubleClick(const Point & position, int tolerance)',
'void EventDispatcher::dispatchMouseLeftButtonPressed(const Point & position, int tolerance)',
'void EventDispatcher::dispatchMouseLeftButtonReleased(const Point & position, int tolerance)',
'void EventDispatcher::dispatchShowPopup(const Point & position, int tolerance)',
'void EventDispatcher::dispatchShortcutPressed(const std::vector<EShortcut> & shortcutsVector)',
'void EventDispatcher::dispatchShortcutReleased(const std::vector<EShortcut> & shortcutsVector)',
'void EventDispatcher::dispatchKeyPressed(const std::string & keyName)',
'void EventDispatcher::dispatchKeyReleased(const std::string & keyName)',
)
def once(s,a,b):
    if s.count(a)!=1:raise ValueError('wheel anchor: '+a)
    return s.replace(a,b,1)
def patch_client(s):
    if 'awaitWheel' in s:raise ValueError('already patched')
    s=once(s,TRY,WAIT+TRY.replace('apply(*first);','if(std::getenv("VCMI_WHEEL049_TEST")) awaitWheel("down", -1);\n\t\t\t\t\tapply(*first);'))
    s=once(s,RETURN,'\t\t\t\t\tif(std::getenv("VCMI_WHEEL049_TEST")) awaitWheel("up", 1);\n'+RETURN)
    s=once(s,CATCH,'\t\t\t\t\tif(std::getenv("VCMI_WHEEL049_TEST")) write("wheel-phase.txt", "failed\\n");\n'+CATCH)
    anchor='\t\t\t\twrite("receipt.txt", "CLIENT_PREVIEW_MATCH 1 3\\n");'
    return once(s,anchor,'\t\t\t\tif(std::getenv("VCMI_WHEEL049_TEST")) write("wheel-phase.txt", "done\\n");\n'+anchor)
def patch_dispatch(s):
    if 'VCMI_WHEEL049_TEST' in s:raise ValueError('already patched')
    s=once(s,DISPATCH,DISPATCH+HOOK)
    for name in BLOCKED:
        a=name+'\n{'
        s=once(s,a,a+BLOCK)
    return once(s,'#include "StdInc.h"','#include "StdInc.h"\n#include <cstdlib>\n#include <fstream>\n#include "../battle/BattleWindow.h"')
def main():
    p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('stage',type=Path);a=p.parse_args()
    client=a.stage/'client/CPlayerInterface.cpp'
    dispatcher='client/gui/EventDispatcher.cpp'
    outputs={client:patch_client(client.read_text()),a.stage/dispatcher:patch_dispatch((a.source/dispatcher).read_text())}
    for path,s in outputs.items():
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(s)
if __name__=='__main__':main()
