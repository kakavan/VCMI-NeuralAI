#!/usr/bin/env python3
"""R30.2: GUI event callbacks, no activeStack wait or modal input interception."""
import argparse
from pathlib import Path
import interactive049_patch as old

GLOBALS=r'''
namespace
{
std::function<bool(int)> wheelEvent049;
std::function<bool(const BattleInterface *, const BattleAction &, const CStack *)> commitEvent049;
}
bool checkpoint049InteractiveWheel(int direction)
{
	auto fn=wheelEvent049;
	return fn && fn(direction);
}
bool checkpoint049InteractiveCommit(const BattleInterface * battle, const BattleAction & action, const CStack * actor)
{
	auto fn=commitEvent049;
	if(!fn) return !std::getenv("VCMI_INTERACTIVE049_DIR");
	return fn(battle,action,actor);
}
'''
CLIENT=r'''
			// Native activation above remains the only turn-entry operation that waits for animations.
			const unsigned rootId=++currentRoot;
			auto log = [](const std::string & line)
			{
				const auto * path=std::getenv("VCMI_TRAIN_LOG");
				if(!path) throw std::runtime_error("050 missing training log");
				std::ofstream out(path,std::ios::app);
				out.exceptions(std::ios::badbit | std::ios::failbit);
				out << line << std::endl;
			};
			MMAI::BAI::V15::checkpoint049MMAIRoot(rootId,false,current.round);
			history.emplace_back(rootId,current);
			if(history.size()>256 || history.front().second.identity!=live)
				throw std::runtime_error("050 history limit or identity");
			write("root-"+std::to_string(rootId)+"-units.txt",current.proof);
			write("root-"+std::to_string(rootId)+"-round.txt",std::to_string(current.round)+"\n");
			log("ROOT049 "+std::to_string(rootId));
			auto cursor=std::make_shared<size_t>(history.size()-1);
			std::weak_ptr<BattleInterface> weak=battleInt;
			auto apply=[live](const PreviewState & wanted)
			{
				checkpoint049ApplyViewRound(*live,wanted.round,wanted.actor,wanted.units,wanted.bonuses);
			};
			wheelEvent049=[=](int direction)->bool
			{
				auto window=weak.lock();
				if(!window || window!=battleInt || !window->makingTurn() || window->hasAnimations()) return false;
				if(direction!=1 && direction!=-1) return false;
				const auto next=static_cast<size_t>(std::max(0,std::min(static_cast<int>(history.size()-1),static_cast<int>(*cursor)+direction)));
				if(next==*cursor) return true;
				const auto previous=*cursor;
				const auto event=++inputSerial;
				try
				{
					apply(history.at(next).second);
					refresh(history.at(next).second,"visit-"+std::to_string(event));
					// Nonblocking native activation: updates queue, actions, cursor, and enables input.
					window->activateStack();
					verify(history.at(next).second);
					*cursor=next;
					write("visit-"+std::to_string(event)+"-selection.txt",std::to_string(history.at(next).first)+"\n");
					logGlobal->info("R30.2 PREVIEW ROOT %d / %d",static_cast<int>(next+1),static_cast<int>(history.size()));
				}
				catch(const std::exception & e)
				{
					apply(history.at(previous).second);
					refresh(history.at(previous).second,"recovered-"+std::to_string(event));
					window->activateStack();
					verify(history.at(previous).second);
					logGlobal->error("R30.2 PREVIEW REJECTED: %s",e.what());
				}
				return true;
			};
			commitEvent049=[=](const BattleInterface * window,const BattleAction & action,const CStack * actor)->bool
			{
				auto active=weak.lock();
				if(!active || active.get()!=window || active!=battleInt || !active->makingTurn() || active->hasAnimations()) return false;
				const auto selected=history.at(*cursor).first;
				const auto & wanted=history.at(*cursor).second;
				if(!actor || actor->unitId()!=wanted.actor || actor->unitSide()!=BattleSide::ATTACKER ||
					action.side!=BattleSide::ATTACKER || !action.isUnitAction() ||
					action.actionType.getNum()<5 || action.actionType.getNum()>9)
				{
					logGlobal->warn("R30.2 only normal unit actions are supported");
					return false;
				}
				verify(wanted);
				if(selected!=rootId)
					MMAI::BAI::V15::checkpoint049MMAIRoot(selected,true,wanted.round);
				write("selected.tmp",std::to_string(rootId)+" "+std::to_string(selected)+" "+std::to_string(wanted.actor)+"\n");
				std::filesystem::rename(base+"/selected.tmp",base+"/selected.txt");
				log("PLAY049 "+std::to_string(rootId)+" "+std::to_string(selected)+" "+std::to_string(wanted.actor));
				history.erase(history.begin()+*cursor+1,history.end());
				wheelEvent049={};
				commitEvent049={};
				logGlobal->info("R30.2 HUMAN ACTION root %d from %d",static_cast<int>(rootId),static_cast<int>(selected));
				return true;
			};
			logGlobal->info("R30.2 HUMAN CONTROL READY: root %d",static_cast<int>(rootId));
			return;
'''
def once(s,a,b):
    if s.count(a)!=1:raise ValueError('event049 anchor: '+a)
    return s.replace(a,b,1)

def patch_client(s):
    s=old.patch_client(s)
    # Keep only values in callbacks: local references would dangle after activeStack returns.
    s=once(s,'auto write = [&](const std::string & name, const std::string & value)','auto write = [base](const std::string & name, const std::string & value)')
    s=once(s,'auto capture = [&]()','auto capture = [live]()')
    s=once(s,'auto verify = [&](const PreviewState & wanted)','auto verify = [capture](const PreviewState & wanted)')
    s=once(s,'auto refresh = [&](const PreviewState & wanted, const std::string & label)','auto refresh = [live,stack,verify,write](const PreviewState & wanted, const std::string & label)')
    s=once(s,'\t\t\t\t// Input is blocked before the interface lock is released for rendering.\n\t\t\t\tbattleInt->windowObject->blockUI(true);','')
    # Remove polling render lambda as well as mandatory input loop.
    start=s.index('\t\t\tauto render = [&](unsigned serial)')
    end=s.index(old.CLIENT.strip('\n'),start)
    s=s[:start]+CLIENT.strip('\n')+s[end+len(old.CLIENT.strip('\n')):]
    s=once(s,'static unsigned currentRoot=0,inputSerial=0,renderSerial=0;','static unsigned currentRoot=0,inputSerial=0;')
    s=once(s,old.AI_DECL,old.AI_DECL+GLOBALS)
    return '#include <functional>\n'+s

def patch_dispatch(s):
    # No key/mouse/shortcut blocking; only wheel while battle window is topmost.
    s=once(s,old.DISPATCH,old.DISPATCH+
        '\tif(std::getenv("VCMI_INTERACTIVE049_DIR") && distance.y && ENGINE->windows().topWindow<BattleWindow>() && checkpoint049InteractiveWheel(distance.y<0?-1:1)) return;\n')
    return once(s,'#include "StdInc.h"','#include "StdInc.h"\n#include <cstdlib>\n#include "../battle/BattleWindow.h"\nbool checkpoint049InteractiveWheel(int direction);')

def patch_battle(s):
    s=once(s,'#include "BattleInterface.h"','#include "BattleInterface.h"\n#include <cstdlib>\nbool checkpoint049InteractiveCommit(const BattleInterface *, const BattleAction &, const CStack *);')
    a='\tcommand.stackNumber = actor ? actor->unitId() : ((command.side == BattleSide::ATTACKER) ? -1 : -2);'
    return once(s,a,a+'\n\tif(std::getenv("VCMI_INTERACTIVE049_DIR") && !checkpoint049InteractiveCommit(this,command,actor)) return;')

def patch_lifecycle(s):
    # These are actual native methods; callbacks must not survive the battle.
    a='void CPlayerInterface::battleEnd(const BattleID & battleID, const BattleResult *br, QuestionID questionID)\n{'
    return once(s,a,a+'\n\twheelEvent049={};\n\tcommitEvent049={};')

def main():
    p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('stage',type=Path);a=p.parse_args()
    pairs={'client/CPlayerInterface.cpp':lambda s:patch_lifecycle(patch_client(s)),
           'server/battles/BattleProcessor.cpp':old.patch_server,
           'client/GameEngine.cpp':old.patch_engine}
    out={a.stage/path:fn((a.stage/path).read_text()) for path,fn in pairs.items()}
    for path,fn in [('client/gui/EventDispatcher.cpp',patch_dispatch),('client/battle/BattleInterface.cpp',patch_battle),('AI/MMAI/BAI/v15/BAI_v15.cpp',old.patch_ai)]:
        out[a.stage/path]=fn((a.source/path).read_text())
    for path,s in out.items():
        path.parent.mkdir(parents=True,exist_ok=True);path.write_text(s)
if __name__=='__main__':main()
