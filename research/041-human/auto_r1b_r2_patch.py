#!/usr/bin/env python3
"""R1B.4: capture both histories; autonomous native suffix on root 48 only."""
import argparse
from pathlib import Path
from graph_r1b_patch import once,H,C,B
HEADER='AI/MMAI/BAI/v15/castle_native039.h'
SERVER='server/battles/BattleProcessor.cpp'
METHODS=r'''
    unsigned checkpointR1BUpdates=0;
    unsigned checkpointR1BMask() const;
    void checkpointR1BPublish() const;
'''
STATE=r'''
unsigned State::checkpointR1BMask() const
{
    unsigned mask=0;
    if(G)
        for(uint32_t id=0;id<14;++id)
            if(G->getByExtraIndex<N::Unit>(id,false))mask|=1u<<id;
    return mask;
}
void State::checkpointR1BPublish() const
{
    const auto * path=std::getenv("VCMI_R1B_HISTORY_DIR");
    if(!path)return;
    const auto file=std::filesystem::path(path)/("state-"+std::to_string(static_cast<int>(side))+".txt");
    auto tmp=file;tmp+=".tmp";
    std::ofstream out(tmp);
    out.exceptions(std::ios::failbit|std::ios::badbit);
    out<<static_cast<int>(side)<<" "<<checkpointR1BUpdates<<" "<<checkpointR1BMask()<<"\n";
    for(auto v:checkpointR1BHistory())out<<v<<" ";
    out<<"\n";out.close();std::filesystem::rename(tmp,file);
}
'''
CAPTURE=r'''
            if(prove)
            {
                portable=state->checkpointR1BHistory();
                if(const auto * history=std::getenv("VCMI_R1B_HISTORY_DIR"))
                {
                    state->checkpointR1BPublish();
                    const auto * dst=std::getenv("VCMI_R1B_GRAPH_OUT");
                    if(!dst)throw std::runtime_error("R1B history output");
                    for(int i=0;i<2;++i)
                    {
                        const auto name="state-"+std::to_string(i)+".txt";
                        if(!std::filesystem::copy_file(std::filesystem::path(history)/name,std::filesystem::path(dst)/name))
                            throw std::runtime_error("R1B history copy");
                    }
                }
            }
'''
POLICY=r'''

namespace
{
class R1BObservationGuard
{
    BattleInfo & battle;
    struct Entry
    {
        CStack * unit;
        std::unique_ptr<battle::CRetaliations> saved;
    };
    std::vector<Entry> entries;
    std::vector<std::byte> bytes;
    std::string proof;
    bool restored=false;
public:
    explicit R1BObservationGuard(BattleInfo & b):battle(b)
    {
        bytes=checkpoint049SerializeUnits(battle,proof);
        for(const auto & u:battle.stacks)
        {
            auto saved=std::make_unique<battle::CRetaliations>(u.get());
            *saved=u->counterAttacks;
            entries.push_back({u.get(),std::move(saved)});
        }
    }
    void restore() noexcept
    {
        if(restored)return;
        for(auto & e:entries)e.unit->counterAttacks=*e.saved;
        restored=true;
    }
    void verify()
    {
        restore();
        std::string now;
        if(checkpoint049SerializeUnits(battle,now)!=bytes || now!=proof)
            throw std::runtime_error("R1B observation changed serialized unit state");
    }
    ~R1BObservationGuard(){restore();}
};
}

DLL_LINKAGE void checkpointR1BPolicy(
    BattleInfo & restored,const std::filesystem::path & history,const std::filesystem::path & bridge,
    std::function<void(CPackForClient &)> & beforePack,
    const std::function<bool(const BattleAction &)> & execute)
{
    struct Portable
    {
        unsigned updates=0,mask=0;
        std::array<int,20> data{};
        std::unique_ptr<CPlayerBattleCallback> callback;
        std::unique_ptr<State> state;
    };
    std::array<Portable,2> sides;
    R1BObservationGuard initGuard(restored);
    for(int i=0;i<2;++i)
    {
        auto & s=sides[i];
        std::ifstream in(history/("state-"+std::to_string(i)+".txt"));
        int side=-1;std::string extra;
        if(!(in>>side>>s.updates>>s.mask) || side!=i || s.mask>=1u<<14 || s.updates>500 ||
           (s.updates==0)!=(s.mask==0))throw std::runtime_error("R1B portable header");
        for(auto & v:s.data)if(!(in>>v))throw std::runtime_error("R1B portable fields");
        if(in>>extra || s.data[4]!=s.data[0]+s.data[2] || s.data[5]!=s.data[1]+s.data[3] ||
           s.data[10]!=s.data[6]+s.data[8] || s.data[11]!=s.data[7]+s.data[9])
            throw std::runtime_error("R1B portable totals");
        auto player=restored.getSidePlayer(static_cast<BattleSide>(i));
        s.callback=std::make_unique<CPlayerBattleCallback>(&restored,player);
        s.state=std::make_unique<State>(15,player.toString(),*s.callback);
    }
    initGuard.verify();
    // Same pre-apply timing as ApplyFirstClientNetPackVisitor.
    auto attacks=[&](const std::vector<BattleStackAttacked> & events)
    {
        R1BObservationGuard observe(restored);
        for(auto & s:sides)
        {
            if(!s.mask)continue;
            for(const auto & e:events)
            {
                const auto * def=s.callback->battleGetStackByID(static_cast<int>(e.stackAttacked),false);
                const auto * att=s.callback->battleGetStackByID(static_cast<int>(e.attackerID),false);
                if(!def)continue;
                const int dmg=static_cast<int>(e.damageAmount);
                const int val=static_cast<int>(e.killedAmount* N::Unit::GetValue(def->unitType()));
                auto present=[&](const CStack * u)
                {
                    if(!u)return false;
                    if(u->unitId()>=14)throw std::runtime_error("R1B unsupported dynamic unit");
                    return (s.mask&(1u<<u->unitId()))!=0;
                };
                if(present(att))
                {
                    const int off=att->unitSide()==BattleSide::LEFT_SIDE?12:16;
                    s.data[off]+=dmg;s.data[off+2]+=val;
                }
                if(present(def))
                {
                    const int off=def->unitSide()==BattleSide::LEFT_SIDE?13:17;
                    s.data[off]+=dmg;s.data[off+2]+=val;
                }
            }
        }
        observe.verify();
    };
    beforePack=[&](CPackForClient & p)
    {
        if(auto * a=dynamic_cast<BattleAttack *>(&p))attacks(a->bsa);
        else if(auto * a=dynamic_cast<StacksInjured *>(&p))attacks(a->stacks);
    };
    try
    {
        for(unsigned n=0;n<500;++n)
        {
            R1BObservationGuard observe(restored);
            const auto * actor=restored.battleGetStackByID(restored.getActiveStackID());
            if(!actor || !actor->alive() || actor->unitId()>=14 || restored.battleGetTacticDist()!=0 ||
               restored.getRound()<0 || restored.getRound()>=30)throw std::runtime_error("R1B autonomous actor/cap");
            const int side=static_cast<int>(actor->unitSide());
            auto & s=sides.at(side);
            s.state->checkpointR1BActive(actor,restored.getRound(),S15::CombatResult::NONE,&s.data);
            s.data=s.state->checkpointR1BHistory();
            s.mask=s.state->checkpointR1BMask();
            ++s.updates;
            const int aid=CastleNative::chooseAt(*s.state,s.updates,Render(s.state.get(),nullptr),bridge);
            auto ba=ToBattleAction(*s.callback,s.state->G->getById<N::Action>(aid),actor);
            observe.verify();
            if(execute(ba)){beforePack={};return;}
        }
        throw std::runtime_error("R1B autonomous action cap");
    }
    catch(...){beforePack={};throw;}
}
'''
DECL=r'''
namespace MMAI::BAI::V15
{
DLL_LINKAGE void checkpointR1BPolicy(BattleInfo &,const std::filesystem::path &,const std::filesystem::path &,
    std::function<void(CPackForClient &)> &,const std::function<bool(const BattleAction &)> &);
}
'''
EXECUTE=r'''
        const auto * history=std::getenv("VCMI_R1B_COLD_HISTORIES");
        const auto * bridge=std::getenv("VCMI_R1B_COLD_BRIDGE");
        if(!history || !bridge)throw std::runtime_error("R1B autonomous input");
        auto write=[&](const char * file,const std::vector<std::byte> & bytes)
        {
            std::ofstream out(dst/file,std::ios::binary);
            out.exceptions(std::ios::badbit|std::ios::failbit);
            out.write(reinterpret_cast<const char *>(bytes.data()),static_cast<std::streamsize>(bytes.size()));
            out.close();
        };
        std::ofstream trace(dst/"suffix-progress.txt");
        trace.exceptions(std::ios::badbit|std::ios::failbit);
        unsigned n=0;
        MMAI::BAI::V15::checkpointR1BPolicy(restored,history,bridge,localServer.beforePack,[&](const BattleAction & ba)
        {
            const auto * actor=restored.battleGetStackByID(restored.getActiveStackID());
            if(!actor || !actor->alive() || actor->unitId()!=ba.stackNumber || actor->unitSide()!=ba.side)
                throw std::runtime_error("R1B autonomous actor identity");
            ++n;
            trace<<n<<" "<<restored.getRound()<<" "<<actor->unitId()<<" "<<ba.toString()<<std::endl;
            const auto packs=localServer.applied;
            if(!handler.battles->actionsProcessor->makePlayerBattleAction(restored,restored.getSidePlayer(actor->unitSide()),ba)
                || handler.gameState().getBattle(bid)!=&restored || localServer.applied<=packs)
                throw std::runtime_error("R1B autonomous rejected action");
            if(n==1)
            {
                std::string proof;
                write("root-post-battle.bin",checkpoint049SerializeBattle(restored));
                write("root-post-units.bin",checkpoint049SerializeUnits(restored,proof));
                write("root-post-randomizer.bin",capture());
            }
            if(const auto winner=restored.battleIsFinished())
            {
                std::ofstream terminal(dst/"suffix-terminal.txt");
                terminal.exceptions(std::ios::badbit|std::ios::failbit);
                terminal<<static_cast<int>(*winner)<<" 0\n";
                for(const auto * u:restored.battleGetStacksIf([](const CStack *){return true;}))
                    terminal<<u->unitId()<<":"<<static_cast<int>(u->unitSide())<<":"<<u->unitType()->getJsonKey()<<":"<<u->getCount()<<"@"<<u->getPosition().toInt()<<"\n";
                terminal.close();
                trace<<"TERMINAL "<<n<<" prefix_executed=0 packs="<<localServer.applied<<std::endl;
                return true;
            }
            handler.battles->flowProcessor->onActionMade(restored,ba,true);
            if(handler.gameState().getBattle(bid)!=&restored || handler.battles->resultProcessor->battleIsEnding(restored))
                throw std::runtime_error("R1B unsupported automatic terminal");
            return false;
        });
'''
def transform(path,s):
    if path==H:
        return once(s,'\tstd::array<int,20> checkpointR1BHistory() const;',METHODS+'\tstd::array<int,20> checkpointR1BHistory() const;')
    if path==C:
        s='#include <filesystem>\n#include <fstream>\n#include <cstdlib>\n'+s
        s=once(s,'std::array<int,20> State::checkpointR1BHistory() const',STATE+'\nstd::array<int,20> State::checkpointR1BHistory() const')
        s=once(s,'side(battle.battleGetMySide())\n{\n}', 'side(battle.battleGetMySide())\n{\n\tcheckpointR1BPublish();\n}')
        s=once(s,'\t}\n}\n\nvoid State::onBattleTriggerEffect','\t}\n\tcheckpointR1BPublish();\n}\n\nvoid State::onBattleTriggerEffect')
        return once(s,'\tlastStats = stats;\n','\tlastStats = stats;\n\t++checkpointR1BUpdates;\n\tcheckpointR1BPublish();\n')
    if path==HEADER:
        s=once(s,'inline int choose(const State & state, int serial, const std::string & render)','inline int chooseAt(const State & state, int serial, const std::string & render,const fs::path & base)')
        s=once(s,'    const auto base = fs::path(std::getenv("VCMI_CASTLE_NATIVE"));\n','')
        return once(s,'    return result;\n}\n}', '    return result;\n}\ninline int choose(const State & state,int serial,const std::string & render)\n{\n    return chooseAt(state,serial,render,fs::path(std::getenv("VCMI_CASTLE_NATIVE")));\n}\n}')
    if path==B:
        s=once(s,'class GameRandomizer;','#include "CStack.h"\nDLL_LINKAGE std::vector<std::byte> checkpoint049SerializeUnits(const BattleInfo &,std::string &);\nclass GameRandomizer;')
        s=once(s,'            if(prove) portable=state->checkpointR1BHistory();',CAPTURE)
        return once(s,'void BAI::activeStack(const BattleID & bid, const CStack * astack)',POLICY+'\nvoid BAI::activeStack(const BattleID & bid, const CStack * astack)')
    if path==SERVER:
        s=once(s,'\tsize_t applied = 0;\n','\tsize_t applied = 0;\n\tstd::function<void(CPackForClient &)> beforePack;\n')
        s=once(s,'void applyPack(CPackForClient & pack) override { world.apply(pack); ++applied; }','void applyPack(CPackForClient & pack) override { if(beforePack)beforePack(pack); world.apply(pack); ++applied; }')
        s=once(s,'DLL_LINKAGE void checkpointR1BLoad(',DECL+'\nDLL_LINKAGE void checkpointR1BLoad(')
        s=once(s,'for(int id:{0,7,24,39,48})','for(int id:{48})')
        a=s.index('        std::ifstream input(plan/"actions.plan");')
        b=s.index('        if(input>>line)throw std::runtime_error("R1B suffix extra input");',a)
        return s[:a]+EXECUTE+s[b+len('        if(input>>line)throw std::runtime_error("R1B suffix extra input");'):]
    raise ValueError(path)
def main():
    p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('stage',type=Path);a=p.parse_args()
    paths=[H,C,HEADER,B,SERVER]
    result={name:transform(name,(a.stage/name).read_text()) for name in paths}
    for name,s in result.items():(a.stage/name).write_text(s)
if __name__=='__main__':main()
