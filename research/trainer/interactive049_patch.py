#!/usr/bin/env python3
"""R30: experimental human-controlled indexed rewind. No scripted actions."""
import argparse
from pathlib import Path
from viewround049_patch import DECL as VIEW_DECL
from live049_patch import ANCHOR, DECL
from checkpoint049_patch import ACTION
from free049_patch import TERMINAL
from wheel049_patch import DISPATCH, BLOCKED
from scrub049_patch import patch_engine as widen_engine
from scrubpresent049_patch import patch_engine as present_engine

AI_DECL='namespace MMAI::BAI::V15 { DLL_LINKAGE void checkpoint049MMAIRoot(unsigned, bool, int); }\n'
def once(s,a,b):
    if s.count(a)!=1:raise ValueError('interactive anchor: '+a)
    return s.replace(a,b,1)

CLIENT=r'''
			currentRoot++;
			auto log = [&](const std::string & line)
			{
				const auto * path = std::getenv("VCMI_TRAIN_LOG");
				if(!path) throw std::runtime_error("050 missing training log");
				std::ofstream out(path,std::ios::app);
				out.exceptions(std::ios::badbit | std::ios::failbit);
				out << line << std::endl;
			};
			MMAI::BAI::V15::checkpoint049MMAIRoot(currentRoot,false,current.round);
			history.emplace_back(currentRoot,current);
			if(history.size()>256 || history.front().second.identity!=live)
				throw std::runtime_error("050 history limit or identity");
			refresh(current,"root-"+std::to_string(currentRoot));
			log("ROOT049 "+std::to_string(currentRoot));
			auto apply = [&](const PreviewState & wanted)
			{
				checkpoint049ApplyViewRound(*live,wanted.round,wanted.actor,wanted.units,wanted.bonuses);
			};
			size_t cursor=history.size()-1;
			try
			{
				for(;;)
				{
					const auto event=++inputSerial;
					write("wheel-phase.txt",std::to_string(event)+"\n");
					logGlobal->info("R30 POSITION %d / %d: wheel to browse, ENTER to play",static_cast<int>(cursor+1),static_cast<int>(history.size()));
					int direction=99;
					{
						auto unlockInterface=vstd::makeUnlockGuard(ENGINE->interfaceMutex);
						const auto deadline=std::chrono::steady_clock::now()+std::chrono::minutes(10);
						while(std::chrono::steady_clock::now()<deadline)
						{
							std::ifstream in(base+"/input-"+std::to_string(event)+".txt");
							if(in>>direction && direction>=-1 && direction<=1) break;
							direction=99;
							std::this_thread::sleep_for(std::chrono::milliseconds(20));
						}
					}
					write("wheel-phase.txt","busy\n");
					if(direction==99) throw std::runtime_error("050 input timeout");
					if(direction==0) break;
					const auto next=static_cast<size_t>(std::max(0,std::min(static_cast<int>(history.size()-1),static_cast<int>(cursor)+direction)));
					if(next==cursor) continue;
					cursor=next;
					const auto & wanted=history.at(cursor).second;
					apply(wanted);
					refresh(wanted,"visit-"+std::to_string(event));
					render(++renderSerial);
					verify(wanted);
					write("visit-"+std::to_string(event)+"-render.txt","PRESENTED "+std::to_string(renderSerial)+"\n");
				}
				const auto selected=history.at(cursor).first;
				const auto & wanted=history.at(cursor).second;
				verify(wanted);
				if(selected!=currentRoot)
					MMAI::BAI::V15::checkpoint049MMAIRoot(selected,true,wanted.round);
				const auto actor=live->battleGetStackByID(wanted.actor);
				if(!actor || !actor->alive() || actor->unitSide()!=BattleSide::ATTACKER)
					throw std::runtime_error("050 selected actor");
				// Publish only while the UI is still blocked. Server consumes on next human action.
				write("selected.tmp",std::to_string(currentRoot)+" "+std::to_string(selected)+" "+std::to_string(wanted.actor)+"\n");
				std::filesystem::rename(base+"/selected.tmp",base+"/selected.txt");
				log("PLAY049 "+std::to_string(currentRoot)+" "+std::to_string(selected)+" "+std::to_string(wanted.actor));
				history.erase(history.begin()+cursor+1,history.end());
				write("wheel-phase.txt","done\n");
				battleInt->stackActivated(actor);
				logGlobal->info("R30 HUMAN CONTROL: root %d, actor %d",static_cast<int>(selected),static_cast<int>(actor->unitId()));
				return;
			}
			catch(...)
			{
				write("wheel-phase.txt","failed\n");
				apply(current);
				refresh(current,"recovered");
				throw;
			}
'''
SERVER=r'''
		if(const auto * folder=std::getenv("VCMI_INTERACTIVE049_DIR"); folder && ba.side==BattleSide::ATTACKER)
		{
			auto & world=gameHandler->gameInfo().gameState();
			auto * live=world.getBattle(battleID);
			if(live!=battle || live->getTacticDist()!=0 || live->stacks.size()!=14 || !ba.isUnitAction()
				|| ba.actionType.getNum()<5 || ba.actionType.getNum()>9)
				throw std::runtime_error("050 unsupported human action");
			const std::filesystem::path preview(folder);
			auto read=[](const std::filesystem::path & path)
			{
				std::ifstream in(path);
				in.exceptions(std::ios::badbit);
				if(!in) throw std::runtime_error("050 missing root proof "+path.string());
				return std::string(std::istreambuf_iterator<char>(in),std::istreambuf_iterator<char>());
			};
			unsigned current=0,selected=0;
			int actor=-1;
			std::ifstream request(preview/"selected.txt");
			if(!(request>>current>>selected>>actor) || !current || !selected || selected>current
				|| ba.stackNumber!=static_cast<unsigned>(actor))
				throw std::runtime_error("050 selection mismatch");
			struct Root
			{
				const BattleInfo * identity;
				int round,active;
				std::vector<std::byte> battle,units,rng,world;
				ViewBonusBytes049 bonuses;
				std::string proof,derived;
			};
			static std::map<unsigned,Root> roots;
			static std::vector<unsigned> activeHistory;
			const Root now{live,live->getRound(),live->getActiveStackID(),battleBytes,unitBytes,rngBytes,
				world.saveToMemory(),checkpoint049CaptureBonusLists(*live),unitProof,checkpoint049DerivedProof(*live)};
			if(current!=roots.size()+1 || roots.size()>=256 || now.proof!=read(preview/("root-"+std::to_string(current)+"-units.txt")))
				throw std::runtime_error("050 current server/client root mismatch");
			roots.emplace(current,now);
			activeHistory.push_back(current);
			const auto position=std::find(activeHistory.begin(),activeHistory.end(),selected);
			if(position==activeHistory.end()) throw std::runtime_error("050 abandoned root selected");
			const auto & target=roots.at(selected);
			if(target.identity!=live || target.active!=actor || target.world!=now.world)
				throw std::runtime_error("050 target identity/world mismatch");
			auto apply=[&](const Root & root)
			{
				checkpoint049ApplyViewRound(*live,root.round,root.active,root.units,root.bonuses);
				CMemorySerializer restore(root.rng);
				restore.iser & *gameHandler->randomizer;
				if(!restore.isFullyRead()) throw std::runtime_error("050 RNG trailing bytes");
			};
			auto verify=[&](const Root & root)
			{
				std::string proof;
				const auto units=checkpoint049SerializeUnits(*live,proof);
				if(world.getBattle(battleID)!=live || world.saveToMemory()!=root.world
					|| live->getRound()!=root.round || live->getActiveStackID()!=root.active
					|| captureBattle()!=root.battle || units!=root.units || proof!=root.proof
					|| captureRandomizer(*gameHandler->randomizer)!=root.rng
					|| checkpoint049CaptureBonusLists(*live)!=root.bonuses || checkpoint049DerivedProof(*live)!=root.derived)
					throw std::runtime_error("050 restored authoritative state mismatch");
			};
			if(selected!=current)
			{
				try { apply(target);verify(target); }
				catch(...) { apply(now);verify(now);throw; }
				activeHistory.erase(position+1,activeHistory.end());
			}
			else verify(now);
			std::ofstream receipt(checkpoint049/"interactive.txt");
			receipt.exceptions(std::ios::badbit | std::ios::failbit);
			receipt << current << " " << selected << " " << actor << " MATCH\n";
			receipt.close();
		}
'''
AI=r'''
namespace
{
struct InteractiveMMAIRoot049
{
	BAI * owner;
	int round;
	State::GlobalStats start,last;
	std::vector<AttackLog> attacks;
	bool morale;
	std::shared_ptr<const Graph::Nodes::Action> previous;
	std::shared_ptr<Graph::Graph> graph;
};
BAI * interactiveOwner049=nullptr;
std::map<unsigned,InteractiveMMAIRoot049> interactiveRoots049;
}
DLL_LINKAGE void checkpoint049MMAIRoot(unsigned id,bool restore,int round)
{
	auto * a=interactiveOwner049;
	if(!a || !a->state || !a->battle || !id || a->battle->battleGetRound()!=round)
		throw std::runtime_error("050 MMAI root unavailable");
	auto & s=*a->state;
	if(!restore)
	{
		if(a->roundcounter!=round || !interactiveRoots049.emplace(id,InteractiveMMAIRoot049{a,a->roundcounter,s.startStats,s.lastStats,s.attackLogs,s.isMorale,a->lastAction,s.G}).second)
			throw std::runtime_error("050 MMAI root capture mismatch");
	}
	else
	{
		const auto & x=interactiveRoots049.at(id);
		if(x.owner!=a || x.round!=round) throw std::runtime_error("050 MMAI historical identity");
		a->roundcounter=x.round;
		s.startStats=x.start;s.lastStats=x.last;
		auto attacks=x.attacks;s.attackLogs.swap(attacks);
		s.isMorale=x.morale;a->lastAction=x.previous;s.G=x.graph;
	}
	if(const auto * folder=std::getenv("VCMI_INTERACTIVE049_DIR"))
	{
		std::ofstream out(std::string(folder)+"/mma-roots.txt",std::ios::app);
		out.exceptions(std::ios::badbit | std::ios::failbit);
		out << (restore?"RESTORE ":"CAPTURE ") << id << " " << round << "\n";
	}
}
'''
INPUT=r'''
namespace
{
bool interactiveInput049(int direction)
{
	const auto * folder=std::getenv("VCMI_INTERACTIVE049_DIR");
	if(!folder) return false;
	const std::string base(folder);
	std::ifstream armed(base+"/wheel-phase.txt");
	unsigned serial=0;
	if(!(armed>>serial) || !serial || !ENGINE->windows().topWindow<BattleWindow>()) return false;
	if(direction>=-1 && direction<=1)
	{
		const auto path=base+"/input-"+std::to_string(serial)+".txt";
		std::ifstream previous(path);
		if(!previous.good())
		{
			std::ofstream out(path);
			out.exceptions(std::ios::badbit | std::ios::failbit);
			out << direction << std::endl;
		}
	}
	return true;
}
}
'''
def patch_client(s):
    if 'VCMI_INTERACTIVE049_DIR' in s:raise ValueError('already patched')
    s=once(s,'if(const auto * folder = std::getenv("VCMI_PREVIEW049_DIR"))','if(const auto * folder = std::getenv("VCMI_INTERACTIVE049_DIR"))')
    s=once(s,'\t\tif(!std::getenv("VCMI_REPLAY042_HUMAN"))\n\t\t\tthrow std::runtime_error("049 preview requires replay");\n\t\tstatic unsigned prompt = 0;\n\t\tif(++prompt == 5 || prompt == 19)','\t\tstatic unsigned currentRoot=0,inputSerial=0,renderSerial=0;\n\t\tif(stack->unitSide()==BattleSide::ATTACKER)')
    s=once(s,'live->getRound() != (prompt == 5 ? 1 : 3)','live->getRound() < 1')
    s=once(s,'static std::optional<PreviewState> first;','static std::vector<std::pair<unsigned,PreviewState>> history;')
    s=once(s,'\n\t\t\tconst auto * marksmen = live->battleGetStackByID(1, false);\n\t\t\tif(!marksmen || marksmen->alive() != (prompt == 5))\n\t\t\t\tthrow std::runtime_error("049 expected marksmen death boundary");','')
    start=s.index('\t\t\tif(prompt == 5)')
    end=s.index('\t\t\t\tfirst.reset();\n\t\t\t}',start)+len('\t\t\t\tfirst.reset();\n\t\t\t}')
    s=s[:start]+CLIENT.rstrip('\n')+s[end:]
    return '#include <algorithm>\n#include <filesystem>\n'+s.replace('using ViewBonusBytes049 =',AI_DECL+'using ViewBonusBytes049 =',1)
def patch_server(s):
    if 'VCMI_INTERACTIVE049_DIR' in s:raise ValueError('already patched')
    s=once(s,DECL,DECL+'\n'+VIEW_DECL)
    s=once(s,ANCHOR,ANCHOR+SERVER)
    s=once(s,'recordAction049 = sequence049 == 1 || sequence049 == 17 || sequence049 == 32 || sequence049 == 33;',
             'recordAction049 = !std::getenv("VCMI_INTERACTIVE049_DIR") && (sequence049 == 1 || sequence049 == 17 || sequence049 == 32 || sequence049 == 33);')
    s=once(s,'if(sequence049 == 1 || sequence049 == 17 || sequence049 == 32 || sequence049 == 33 || sequence049 == 72)',
             'if(!std::getenv("VCMI_INTERACTIVE049_DIR") && (sequence049 == 1 || sequence049 == 17 || sequence049 == 32 || sequence049 == 33 || sequence049 == 72))')
    s=once(s,ACTION,ACTION+'\n\tif(std::getenv("VCMI_INTERACTIVE049_DIR") && !result) throw std::runtime_error("050 rejected native action");')
    end='\tresultProcessor->setBattleResult(battle, resultType, victoriusSide);'
    return '#include <algorithm>\n#include <iterator>\n'+once(s,end,TERMINAL.replace('VCMI_FREE049_DIR','VCMI_INTERACTIVE049_DIR')+end)
def patch_ai(s):
    s=once(s,'using AT = S15::ActionType;','using AT = S15::ActionType;\n'+AI)
    s=once(s,'state = initState(battle.get());','state = initState(battle.get());\n\tif(std::getenv("VCMI_INTERACTIVE049_DIR"))\n\t{\n\t\tif(battle->battleGetMySide()!=BattleSide::RIGHT_SIDE || interactiveOwner049) throw std::runtime_error("050 MMAI battle scope");\n\t\tinteractiveOwner049=this;\n\t}')
    return '#include <map>\n#include <fstream>\n#include <cstdlib>\n'+s
def patch_dispatch(s):
    s=once(s,DISPATCH,INPUT+DISPATCH+'	if(distance.y && interactiveInput049(distance.y<0?-1:1)) return;\n')
    for name in BLOCKED:
        a=name+'\n{'
        if 'dispatchKeyPressed' in name:
            hook='\n\tif(interactiveInput049((keyName=="Return" || keyName=="Enter" || keyName=="RETURN" || keyName=="ENTER" || keyName=="Keypad Enter")?0:99)) return;\n'
        else:
            hook='\n\tif(interactiveInput049(99)) return;\n'
        s=once(s,a,a+hook)
    return once(s,'#include "StdInc.h"','#include "StdInc.h"\n#include <cstdlib>\n#include <fstream>\n#include "../battle/BattleWindow.h"\nnamespace { bool interactiveInput049(int direction); }')
def patch_engine(s):
    # Reuse R29.1 GUI redraw + after-present acknowledgment, no PNG collection.
    s=present_engine(widen_engine(s))
    s=once(s,' || scrubRequest > 64','')
    return once(s,'\t\tscreenHandlerInstance->screenShot();\n','')
def main():
    p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('stage',type=Path);a=p.parse_args()
    pairs={'client/CPlayerInterface.cpp':patch_client,'server/battles/BattleProcessor.cpp':patch_server,'client/GameEngine.cpp':patch_engine}
    out={a.stage/path:fn((a.stage/path).read_text()) for path,fn in pairs.items()}
    for path,fn in [('client/gui/EventDispatcher.cpp',patch_dispatch),('AI/MMAI/BAI/v15/BAI_v15.cpp',patch_ai)]:
        out[a.stage/path]=fn((a.source/path).read_text())
    for path,s in out.items():
        path.parent.mkdir(parents=True,exist_ok=True);path.write_text(s)
if __name__=='__main__':main()
