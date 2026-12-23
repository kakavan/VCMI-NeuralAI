#!/usr/bin/env python3
"""Build a guarded handoff on top of the verified native human replay hook."""
import argparse
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'041-human'))
from native_replay042 import patch as replay_patch,HOOK
from import_human041 import need

def patch(source):
    s=replay_patch(source)
    need(s.count(HOOK)==1,'replay hook identity')
    hook=HOOK.replace('if(const auto * replay = std::getenv("VCMI_REPLAY042_HUMAN"))',
        'static bool trainer048Released = false;\n\tif(!trainer048Released) if(const auto * replay = std::getenv("VCMI_REPLAY042_HUMAN"))',1)
    anchor='\t\tint actor, type, count, h[2] = {-1,-1};'
    need(hook.count(anchor)==1,'replay extraction anchor')
    hook=hook.replace(anchor,'''		moves >> std::ws;
		if(moves.eof())
		{
			const auto * gate = std::getenv("VCMI_TRAINER048_GATE");
			if(!gate) fail();
			logGlobal->info("TRAINER048_WAIT_HANDOFF");
			bool ok = false;
			for(int i=0;i<2400;++i)
			{
				std::ifstream release(gate);
				std::string token;
				if(release >> token)
				{
					if(token != "GO") fail();
					ok = true;
					break;
				}
				std::this_thread::sleep_for(std::chrono::milliseconds(50));
			}
			if(!ok) fail();
			trainer048Released = true;
			logGlobal->info("TRAINER048_HANDOFF");
			battleInt->stackActivated(stack);
			return;
		}
'''+anchor,1)
    return '#include <thread>\n#include <chrono>\n'+s.replace(HOOK,hook,1)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('cmd',choices=['patch']);p.add_argument('source',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
    need(not a.output.exists(),'patch output already exists')
    a.output.write_text(patch(a.source.read_text()))
