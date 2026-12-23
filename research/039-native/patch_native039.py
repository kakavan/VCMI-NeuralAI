#!/usr/bin/env python3
"""Apply fail-closed native pilot hooks to a PRIVATE copy of the old patched source."""
import argparse
from pathlib import Path
import shutil
import subprocess

HERE=Path(__file__).resolve().parent
PIN="5f7a0bcededbbf955621cc11ca6fbaba3aeb191c"
FILES=("AI/MMAI/BAI/v15/BAI_v15.cpp","server/battles/BattleProcessor.cpp","lib/CStack.cpp")

def once(s,a,b):
    if s.count(a)!=1:raise ValueError("unexpected source marker: "+a[:160])
    return s.replace(a,b,1)

def transform(path,s):
    if path==FILES[0]:
        s=once(s,'#include "BAI/v15/BAI_v15.h"','#include "BAI/v15/BAI_v15.h"\n#include "castle_native039.h"')
        s=once(s,'\tstate->onBattleEnd(*br, roundcounter);','\tstate->onBattleEnd(*br, roundcounter);\n\tif(CastleNative::enabled()) return;')
        s=once(s,'\t\tlogger.error("Falling back to BattleAI due to MMAI error: " + std::string(e.what()));',
               '\t\tif(CastleNative::enabled()) {\n\t\t\tlogger.error("CASTLE_NATIVE_FAILED: " + std::string(e.what()));\n\t\t\tstd::exit(86);\n\t\t}\n\t\tlogger.error("Falling back to BattleAI due to MMAI error: " + std::string(e.what()));')
        s=once(s,'\tbattleAIAction.reset();\n\n\tif(const auto ba = maybeBuildAutoAction(astack, bid))',
               '''\tbattleAIAction.reset();
\tif(CastleNative::enabled())
\t{
\t\tstate->onActiveStack(astack, roundcounter);
\t\tif(roundcounter >= S15::MAX_ROUNDS) throw std::runtime_error("CASTLE_NATIVE_ROUND_LIMIT");
\t\tconst int a = CastleNative::choose(*state, getActionTotalCalls+1, renderANSI());
\t\tauto action = state->G->getById<N::Action>(a);
\t\tif(!action->isActive) throw std::runtime_error("Castle action inactive");
\t\t++getActionTotalCalls;
\t\tlastAction = action;
\t\tlogger.info("CASTLE_NATIVE_ACTION %d", a);
\t\tcb->battleMakeUnitAction(bid, ToBattleAction(*battle, action, astack));
\t\treturn;
\t}

\tif(const auto ba = maybeBuildAutoAction(astack, bid))''')
    elif path==FILES[1]:
        s=once(s,'#include "../../lib/networkPacks/PacksForClientBattle.h"',
               '#include "../../lib/networkPacks/PacksForClientBattle.h"\n#include "../../lib/networkPacks/StackLocation.h"\n#include <array>')
        s=once(s,'\tstartBattle(first, second, int3(x,y,z), heroA, heroB, position, town);',
               '''\tif(std::getenv("VCMI_CASTLE_NATIVE"))
\t{
\t\tif(!heroA || !heroB || town || first->id != heroA->id || second->id != heroB->id ||
\t\t   !first->getOwner().isValidPlayer() || !second->getOwner().isValidPlayer() || first->getOwner() == second->getOwner())
\t\t\tthrow std::runtime_error("Castle needs two distinct player heroes in a field battle");
\t\tconst std::array<int,7> qty{100,70,50,30,20,10,5};
\t\tconst std::array<int,7> rows{0,2,4,5,6,8,10};
\t\tfor(const auto * obj : {first,second})
\t\t{
\t\t\tfor(int i=0;i<7;++i) if(obj->hasStackAtSlot(SlotID(i)))
\t\t\t\tif(!gameHandler->eraseStack(StackLocation(obj->id,SlotID(i)),true))
\t\t\t\t\tthrow std::runtime_error("Castle erase stack failed");
\t\t\tfor(int i=0;i<7;++i)
\t\t\t\tif(!gameHandler->insertNewStack(StackLocation(obj->id,SlotID(i)),CreatureID(2*i+1).toCreature(),qty[i]))
\t\t\t\t\tthrow std::runtime_error("Castle insert stack failed");
\t\t}
\t\tposition = BattleLayout{};
\t\tfor(int i=0;i<7;++i)
\t\t{
\t\t\tbool wide=(i==2 || i==5 || i==6);
\t\t\tposition.units[BattleSide::ATTACKER][i]=BattleHex(static_cast<si16>(rows[i]*17+(wide?2:1)));
\t\t\tposition.units[BattleSide::DEFENDER][i]=BattleHex(static_cast<si16>(rows[i]*17+(wide?14:15)));
\t\t}
\t\tposition.tacticsAllowed=false;
\t\tposition.obstaclesAllowed=false;
\t\tstartBattle(first,second,int3(x,y,z),nullptr,nullptr,position,nullptr);
\t\treturn;
\t}
\tstartBattle(first, second, int3(x,y,z), heroA, heroB, position, town);''')
        s=once(s,'\t//send info about battles\n\tBattleStart bs;',
               '''\tif(std::getenv("VCMI_CASTLE_NATIVE"))
\t{
\t\tterrain=ETerrainId::DIRT;
\t\tconst auto * info=LIBRARY->terrainTypeHandler->getById(terrain);
\t\tif(info->battleFields.empty()) throw std::runtime_error("Castle dirt battlefield missing");
\t\tbattlefieldType=BattleField(*info->battleFields.begin());
\t}

\t//send info about battles
\tBattleStart bs;''')
        s=once(s,'\t\tif(std::getenv("VCMI_LAB019_REPLAY"))\n\t\t{\n\t\t\tstd::ifstream expected',
               '\t\tif(std::getenv("VCMI_LAB019_REPLAY") && !std::getenv("VCMI_CASTLE_NATIVE"))\n\t\t{\n\t\t\tstd::ifstream expected')
        s=once(s,'\tassert(battle);\n\n\t//add battle bonuses',
               '''\tassert(battle);
\tif(std::getenv("VCMI_CASTLE_NATIVE"))
\t{
\t\tconst std::array<int,7> qty{100,70,50,30,20,10,5};
\t\tif(battle->stacks.size()!=14) throw std::runtime_error("Castle expected 14 stacks");
\t\tstd::array<std::array<std::array<int,7>,7>,2> stats{};
\t\tstd::array<std::array<bool,7>,2> seen{};
\t\tfor(const auto & s:battle->stacks)
\t\t{
\t\t\tconst int side=static_cast<int>(s->unitSide());
\t\t\tconst int slot=s->unitSlot().getNum();
\t\t\tif(side<0 || side>1 || slot<0 || slot>6 || seen[side][slot] ||
\t\t\t   s->unitType()->getIndex()!=2*slot+1 || s->getCount()!=qty[slot])
\t\t\t\tthrow std::runtime_error("Castle initial creature mismatch");
\t\t\tseen[side][slot]=true;
\t\t\tstats[side][slot]={static_cast<int>(s->getAttack(false)),static_cast<int>(s->getDefense(false)),
\t\t\t\tstatic_cast<int>(s->getMinDamage(false)),static_cast<int>(s->getMaxDamage(false)),
\t\t\t\tstatic_cast<int>(s->getMovementRange()),static_cast<int>(s->getFirstHPleft()),static_cast<int>(s->unitType()->getMaxHealth())};
\t\t}
\t\tif(stats[0]!=stats[1]) throw std::runtime_error("Castle initial armies unequal");
\t\tstd::ofstream proof(labFile019("castle-initial.txt"));
\t\tproof.exceptions(std::ios::failbit|std::ios::badbit);
\t\tfor(int i=0;i<7;++i) {
\t\t\tproof<<i<<' '<<qty[i];
\t\t\tfor(auto v:stats[0][i]) proof<<' '<<v;
\t\t\tproof<<'\\n';
\t\t}
\t}

\t//add battle bonuses''')
    elif path==FILES[2]:
        s=once(s,'#include "StdInc.h"','#include "StdInc.h"\n#include <cstdlib>')
        s=once(s,'\tif(base) //stack originating from "real" stack in garrison -> attach to it',
               '''\tif(std::getenv("VCMI_CASTLE_NATIVE"))
\t{
\t\t// Training arena only: exclude the saved heroes' bonus trees.
\t\tattachTo(*battleInfo);
\t\tattachToSource(*typeID.toCreature());
\t}
\telse if(base) //stack originating from "real" stack in garrison -> attach to it''')
    else:raise ValueError(path)
    return s

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--src',type=Path,required=True)
    a=p.parse_args()
    src=a.src.resolve()
    if subprocess.check_output(['git','-C',str(src),'rev-parse','HEAD'],text=True).strip()!=PIN:
        raise ValueError('unexpected source commit')
    if 'castle-native039' not in str(src):raise ValueError('refuse to change original source')
    stamp=src/'.castle-native039'
    if stamp.exists():
        if stamp.read_text().strip()!=PIN:raise ValueError('patch stamp mismatch')
        path=src/FILES[2]
        if not path.is_file() or path.is_symlink() or not path.resolve().is_relative_to(src):
            raise ValueError('unsafe private source path: '+str(path))
        data=path.read_text()
        old='\t\t// Training arena only: exclude the saved heroes\' bonus trees.\n\t\tattachTo(*battle);'
        new=old.replace('attachTo(*battle);','attachTo(*battleInfo);')
        if data.count(old)==1 and new not in data:
            path.write_text(data.replace(old,new,1))
            print('NATIVE039_R1_CSTACK_FIXED',flush=True)
        elif data.count(new)==1 and old not in data:
            print('NATIVE039_R1_ALREADY_FIXED',flush=True)
        else:
            raise ValueError('unexpected installed CStack patch; refusing to overwrite')
        print('NATIVE_PATCH_ALREADY_APPLIED');return
    for f in FILES:
        path=src/f
        if not path.is_file() or path.is_symlink() or not path.resolve().is_relative_to(src):
            raise ValueError('unsafe private source path: '+str(path))
    changes={f:transform(f,(src/f).read_text()) for f in FILES}
    for f,s in changes.items():(src/f).write_text(s)
    shutil.copy2(HERE/'castle_native039.h',src/'AI/MMAI/BAI/v15/castle_native039.h')
    stamp.write_text(PIN+'\n')
    print('NATIVE_PATCH_APPLIED',flush=True)

if __name__=='__main__':main()
