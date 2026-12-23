#!/usr/bin/env python3
import argparse
from pathlib import Path
from rewind048_patch import patch as patch_handoff
ANCHOR='void EventDispatcher::dispatchMouseScrolled(const Point & distance, const Point & position)\n{\n'
HOOK=r'''
	if(distance.y < 0)
	{
		if(const auto * folder = std::getenv("VCMI_TRAINER048_WHEEL"))
		{
			const std::string base(folder);
			std::ifstream armed(base + "/wheel-armed");
			std::string token;
			if(armed >> token)
			{
				std::ofstream out(base + "/wheel-request", std::ios::app);
				if(out)
				{
					out << token << '\n';
					out.flush();
					if(out) return;
				}
			}
		}
	}
'''
def patch_wheel(s):
    if s.count(ANCHOR)!=1 or 'VCMI_TRAINER048_WHEEL' in s:raise ValueError('wheel anchor mismatch')
    return '#include <cstdlib>\n#include <fstream>\n'+s.replace(ANCHOR,ANCHOR+HOOK,1)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('player',type=Path);p.add_argument('dispatcher',type=Path);p.add_argument('out',type=Path);a=p.parse_args()
    outputs={'patched.cpp':patch_handoff(a.player.read_text()),'dispatcher-patched.cpp':patch_wheel(a.dispatcher.read_text())}
    for name in outputs:
        if (a.out/name).exists():raise ValueError('patch output exists')
    for name,data in outputs.items():(a.out/name).write_text(data)
