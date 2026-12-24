#!/usr/bin/env python3
"""Capture actual native rendered frames at stable replay human prompts."""
import argparse
from pathlib import Path

CLIENT='\tif(const auto * replay = std::getenv("VCMI_REPLAY042_HUMAN"))'
ENGINE='\twindows().onFrameRendered();'
SHOT='\tconst boost::filesystem::path filePath = outPath / ("screenshot-" + vstd::getDateTimeISO8601Basic(std::time(nullptr)) + ".png");'
CHAT='\tMetaString txt;\n\ttxt.appendTextID("vcmi.client.screenShot");'
HEADERS='#include <cstdlib>\n#include <fstream>\n#include <chrono>\n#include <thread>\n'
CLIENT_HOOK=r'''
	if(const auto * folder = std::getenv("VCMI_FRAME049_DIR"))
	{
		if(!std::getenv("VCMI_REPLAY042_HUMAN"))
			throw std::runtime_error("049 frame capture requires replay");
		static unsigned frameSerial = 0;
		const auto serial = ++frameSerial;
		const std::string base(folder);
		battleInt->stackActivated(stack);
		ENGINE->windows().totalRedraw();
		{
			std::ofstream out(base + "/request", std::ios::trunc);
			out.exceptions(std::ios::badbit | std::ios::failbit);
			out << serial << std::endl;
		}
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
		if(!ready)
			throw std::runtime_error("049 render capture timeout");
	}
'''
ENGINE_HOOK=r'''
	if(const auto * folder = std::getenv("VCMI_FRAME049_DIR"))
	{
		const std::string base(folder);
		unsigned requested = 0;
		std::ifstream request(base + "/request");
		static unsigned captured = 0;
		if(request >> requested && requested != captured)
		{
			if(requested != captured + 1 || !windows().topWindow<BattleWindow>())
				throw std::runtime_error("049 render capture boundary mismatch");
			screenHandlerInstance->screenShot();
			std::ofstream done(base + "/done", std::ios::trunc);
			done.exceptions(std::ios::badbit | std::ios::failbit);
			done << requested << std::endl;
			captured = requested;
		}
	}
'''
SHOT_HOOK=r'''	boost::filesystem::path filePath = outPath / ("screenshot-" + vstd::getDateTimeISO8601Basic(std::time(nullptr)) + ".png");
	const auto * frameFolder = std::getenv("VCMI_FRAME049_DIR");
	if(frameFolder)
	{
		std::ifstream in(std::string(frameFolder) + "/request");
		unsigned serial = 0;
		if(!(in >> serial) || serial == 0)
			throw std::runtime_error("049 screenshot request missing");
		filePath = boost::filesystem::path(frameFolder) / ("frame-" + std::to_string(serial) + ".png");
		if(boost::filesystem::exists(filePath))
			throw std::runtime_error("049 duplicate screenshot");
	}'''
def once(s,a,b):
    if s.count(a)!=1:raise ValueError('frame patch anchor: '+a)
    return s.replace(a,b,1)
def patch_client(s):
    if 'VCMI_FRAME049_DIR' in s:raise ValueError('already patched')
    return HEADERS+once(s,CLIENT,CLIENT_HOOK+CLIENT)
def patch_engine(s):
    if 'VCMI_FRAME049_DIR' in s:raise ValueError('already patched')
    return HEADERS+'#include "battle/BattleWindow.h"\n'+once(s,ENGINE,ENGINE_HOOK+'\n'+ENGINE)
def patch_screen(s):
    if 'VCMI_FRAME049_DIR' in s:raise ValueError('already patched')
    return HEADERS+once(once(s,SHOT,SHOT_HOOK),CHAT,'\tif(frameFolder) return;\n'+CHAT)
def main():
    p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('stage',type=Path);a=p.parse_args()
    client=a.stage/'client/CPlayerInterface.cpp'
    outputs={client:patch_client(client.read_text())}
    for path,fn in [('client/GameEngine.cpp',patch_engine),('clientsdl2/render/ScreenHandler.cpp',patch_screen),('clientsdl3/render/ScreenHandler.cpp',patch_screen)]:
        outputs[a.stage/path]=fn((a.source/path).read_text())
    for path,content in outputs.items():
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(content)
if __name__=='__main__':main()
