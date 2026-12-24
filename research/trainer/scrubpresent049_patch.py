#!/usr/bin/env python3
"""R29.1: full GUI-thread redraw, native screenshot, then presentation receipt."""
import argparse
from pathlib import Path
from preview049_patch import ENGINE_HOOK
from frame049_patch import patch_screen as frame_screen

PRESENT='\t\tscreenHandlerInstance->presentScreenTexture();'
REDRAW='\twindows().simpleRedraw();'
TEXTURE='\tscreenHandlerInstance->updateScreenTexture();'
OLD=ENGINE_HOOK.replace('requested > 2','requested > 64')
PREPARE=r'''
	const auto * scrubFolder = std::getenv("VCMI_PREVIEW049_DIR");
	unsigned scrubRequest = 0;
	static unsigned scrubCaptured = 0;
	if(scrubFolder)
	{
		std::ifstream request(std::string(scrubFolder)+"/request");
		if(request >> scrubRequest && scrubRequest != scrubCaptured)
		{
			if(scrubRequest != scrubCaptured+1 || scrubRequest > 64 || !windows().topWindow<BattleWindow>())
				throw std::runtime_error("049 scrub frame request boundary");
			// A full GUI-thread redraw, including the battlefield GPU layer.
			windows().totalRedraw();
		}
	}
'''
CAPTURE=r'''
	if(scrubFolder && scrubRequest && scrubRequest != scrubCaptured)
	{
		screenHandlerInstance->screenShot();
		std::ofstream drawn(std::string(scrubFolder)+"/drawn", std::ios::trunc);
		drawn.exceptions(std::ios::badbit | std::ios::failbit);
		drawn << scrubRequest << std::endl;
		drawn.close();
		scrubCaptured = scrubRequest;
	}
'''
ACK=r'''
		if(const auto * folder = std::getenv("VCMI_PREVIEW049_DIR"))
		{
			std::scoped_lock interfaceLock(ENGINE->interfaceMutex);
			const std::string base(folder);
			std::ifstream drawn(base+"/drawn");
			static unsigned presented = 0;
			unsigned serial=0;
			if(drawn >> serial && serial != presented)
			{
				if(serial != presented+1 || !windows().topWindow<BattleWindow>())
					throw std::runtime_error("049 scrub present boundary");
				std::ofstream done(base+"/done",std::ios::trunc);
				done.exceptions(std::ios::badbit | std::ios::failbit);
				done << serial << std::endl;
				done.close();
				presented=serial;
				logGlobal->info("SCRUB049_PRESENTED %d",static_cast<int>(serial));
			}
		}
'''
HOLD=r'''
						// Let the GUI render this position before accepting another wheel event.
						{
							auto unlockInterface = vstd::makeUnlockGuard(ENGINE->interfaceMutex);
							std::this_thread::sleep_for(std::chrono::milliseconds(1200));
						}
						verify(wanted);
'''
def once(s,a,b):
    if s.count(a)!=1:raise ValueError('scrubpresent anchor: '+a)
    return s.replace(a,b,1)
def patch_engine(s):
    if 'SCRUB049_PRESENTED' in s:raise ValueError('already patched')
    s=once(s,OLD,'')
    s=once(s,REDRAW,PREPARE+REDRAW)
    s=once(s,TEXTURE,TEXTURE+CAPTURE)
    return once(s,PRESENT,PRESENT+ACK)
def patch_client(s):
    anchor='\t\t\t\t\t\trender(serial);\n\t\t\t\t\t\tverify(wanted);'
    s=once(s,anchor,anchor+HOLD.rstrip('\n'))
    return once(s,'SCRUB049_READY: 19 positions. Wheel down = older; up = newer. Return to position 19 to resume.',
        'SCRUB049_READY: 19 positions. Turn the wheel slowly; each position is held for 1.2 seconds. Return to 19 to resume.')
def patch_screen(s):
    return frame_screen(s).replace('VCMI_FRAME049_DIR','VCMI_PREVIEW049_DIR')
def main():
    p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('stage',type=Path);a=p.parse_args()
    outputs={a.stage/path:fn((a.stage/path).read_text()) for path,fn in [('client/GameEngine.cpp',patch_engine),('client/CPlayerInterface.cpp',patch_client)]}
    for path in ('clientsdl2/render/ScreenHandler.cpp','clientsdl3/render/ScreenHandler.cpp'):
        outputs[a.stage/path]=patch_screen((a.source/path).read_text())
    for path,s in outputs.items():
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(s)
if __name__=='__main__':main()
