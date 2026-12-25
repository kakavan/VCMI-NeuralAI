#!/usr/bin/env python3
"""R1B.1: load historical snapshots in a new native process, before its first action."""
import argparse
from pathlib import Path
import checkpoint049_patch as C

def once(s,a,b):
    if s.count(a)!=1:raise ValueError('R1B.1 anchor '+a[:120])
    return s.replace(a,b,1)

LIB=r'''
// Do not change the persisted BattleInfo serialization format.
void BattleInfo::checkpointR1BSetLayout(const BattleLayout & value)
{
    *layout = value;
}

namespace
{
std::vector<std::byte> r1bRead(const std::filesystem::path & p)
{
    const auto size = std::filesystem::file_size(p);
    if(!size || size > 64ULL*1024*1024) throw std::runtime_error("R1B snapshot size");
    std::vector<std::byte> out(size);
    std::ifstream f(p,std::ios::binary);
    f.exceptions(std::ios::failbit | std::ios::badbit);
    f.read(reinterpret_cast<char *>(out.data()),static_cast<std::streamsize>(size));
    return out;
}
std::string r1bText(const std::filesystem::path & p)
{
    const auto v=r1bRead(p);
    return std::string(reinterpret_cast<const char *>(v.data()),v.size());
}
void r1bWrite(const std::filesystem::path & p,const std::vector<std::byte> & v)
{
    std::ofstream f(p,std::ios::binary);
    f.exceptions(std::ios::failbit | std::ios::badbit);
    f.write(reinterpret_cast<const char *>(v.data()),static_cast<std::streamsize>(v.size()));
    f.close();
}
}
DLL_LINKAGE void checkpointR1BLoad(const std::filesystem::path & p,const std::filesystem::path & out,const std::function<void(CGameState &, BattleInfo &, GameRandomizer &)> & execute)
{
    // All reconstruction inputs are files; no live battle/layout argument.
    const auto worldBytes=r1bRead(p/"world.bin");
    const auto battleBytes=r1bRead(p/"battle.bin");
    const auto unitBytes=r1bRead(p/"units.bin");
    const auto rngBytes=r1bRead(p/"randomizer.bin");
    const auto proofExpected=r1bText(p/"units.txt");
    const auto derivedExpected=r1bText(p/"derived.txt");
    CGameState restoredWorld;
    restoredWorld.preInit(LIBRARY);
    restoredWorld.loadFromMemory(worldBytes,nullptr);
    if(!restoredWorld.currentBattles.empty())throw std::runtime_error("R1B world already has battle");
    auto restored=std::make_unique<BattleInfo>(&restoredWorld);
    CMemorySerializer br(battleBytes);
    br.iser.cb=&restoredWorld;
    br.iser & *restored;
    BattleLayout decoded;
    for(auto side:{BattleSide::ATTACKER,BattleSide::DEFENDER})
    {
        for(auto & hex:decoded.units[side])br.iser & hex;
        for(auto & hex:decoded.warMachines[side])br.iser & hex;
        br.iser & decoded.commanders[side];
    }
    br.iser & decoded.tacticsAllowed;
    br.iser & decoded.obstaclesAllowed;
    if(!br.isFullyRead())throw std::runtime_error("R1B battle/layout trailing bytes");
    restored->checkpointR1BSetLayout(decoded);
    auto * copy=restored.get();
    restoredWorld.currentBattles.push_back(std::move(restored));
    copy->localInit();
    CMemorySerializer ur(unitBytes);
    std::vector<std::pair<uint32_t,JsonNode>> states;
    ur.iser & states;
    if(!ur.isFullyRead() || states.size()!=copy->stacks.size())throw std::runtime_error("R1B unit coverage");
    for(size_t i=0;i<states.size();++i)
    {
        auto & u=copy->stacks.at(i);
        if(u->unitId()!=states[i].first)throw std::runtime_error("R1B unit identity");
        u->load(states[i].second);
    }
    GameRandomizer rng(restoredWorld);
    CMemorySerializer rr(rngBytes);
    rr.iser & rng;
    if(!rr.isFullyRead())throw std::runtime_error("R1B rng trailing bytes");
    std::string proof;
    if(checkpoint049SerializeBattle(*copy)!=battleBytes ||
       checkpoint049SerializeUnits(*copy,proof)!=unitBytes || proof!=proofExpected ||
       checkpoint049DerivedProof(*copy)!=derivedExpected)
        throw std::runtime_error("R1B restored state mismatch");
    std::ifstream before(p/"before.txt");
    int round=-1,actor=-1;
    if(!(before>>round>>actor) || round!=copy->getRound() || actor!=copy->getActiveStackID())
        throw std::runtime_error("R1B active actor mismatch");
    // Re-check after derived queries, including the actual independent RNG.
    const auto b=checkpoint049SerializeBattle(*copy);
    const auto u=checkpoint049SerializeUnits(*copy,proof);
    CMemorySerializer rw;
    rw.oser & rng;
    const auto r=rw.extractBuffer();
    if(b!=battleBytes || u!=unitBytes || proof!=proofExpected || r!=rngBytes)
        throw std::runtime_error("R1B state changed during check");
    r1bWrite(out/"battle.bin",b);
    r1bWrite(out/"units.bin",u);
    r1bWrite(out/"randomizer.bin",r);
    std::ofstream f(out/"receipt.txt");
    f.exceptions(std::ios::failbit | std::ios::badbit);
    f<<"R1B_COLD_MATCH "<<round<<" "<<actor<<"\n";
    f.close();
    execute(restoredWorld,*copy,rng);
}
'''
PROBE=r'''
    if(const auto * roots = std::getenv("VCMI_CHECKPOINT_R1B_ROOTS"))
    {
        static bool checked=false;
        if(!checked)
        {
            checked=true;
            const auto * output=std::getenv("VCMI_CHECKPOINT_R1B_PROOF");
            const auto * training=std::getenv("VCMI_TRAIN_LOG");
            if(!output || !training)throw std::runtime_error("R1B missing output/log");
            std::ifstream existing(training);
            if(!existing)throw std::runtime_error("R1B missing native log");
            std::string line;
            while(std::getline(existing,line))
                if(line.rfind("ACTION ",0)==0)throw std::runtime_error("R1B bootstrap already executed action");
            auto captureRng=[&](){CMemorySerializer m;m.oser & *gameHandler->randomizer;return m.extractBuffer();};
            const auto b=checkpoint049SerializeBattle(*battle);
            std::string proof;
            const auto u=checkpoint049SerializeUnits(*battle,proof);
            const auto r=captureRng();
            const auto derived=checkpoint049DerivedProof(*battle);
            for(int id:{0,7,24,39,48})
            {
                const auto name="root-"+std::to_string(id);
                const auto dst=std::filesystem::path(output)/name;
                if(!std::filesystem::create_directory(dst))throw std::runtime_error("R1B output exists");

    auto executeSuffix = [&](CGameState & world, BattleInfo & restored, GameRandomizer & rng)
    {
        const auto * plans = std::getenv("VCMI_CHECKPOINT_R1B_PLANS");
        if(!plans)throw std::runtime_error("R1B suffix plans absent");
        const auto plan = std::filesystem::path(plans)/name;
        const auto shadowLog=(dst/"suffix-actions.txt").string();
        if(std::filesystem::exists(shadowLog))throw std::runtime_error("R1B suffix log exists");
        Checkpoint049LogScope logScope(shadowLog.c_str());
        Checkpoint049LocalServer localServer(world);
        auto borrowed=std::shared_ptr<CGameState>(&world,[](CGameState *){});
        CGameHandler handler(localServer,borrowed);
        CMemorySerializer rs;rs.oser & rng;
        auto initialRng=rs.extractBuffer();
        CMemorySerializer rr(initialRng);rr.iser & *handler.randomizer;
        auto capture=[&](){CMemorySerializer m;m.oser & *handler.randomizer;return m.extractBuffer();};
        if(!rr.isFullyRead() || capture()!=initialRng)throw std::runtime_error("R1B suffix rng");
        const auto bid=restored.getBattleID();
        if(handler.gameState().getBattle(bid)!=&restored)throw std::runtime_error("R1B suffix world");
        std::ifstream input(plan/"actions.plan");
        unsigned total=0;
        if(!(input>>total) || !total || total>1000)throw std::runtime_error("R1B suffix count");
        std::string line;
        std::getline(input,line);
        auto write=[&](const char * file,const std::vector<std::byte> & bytes)
        {
            std::ofstream out(dst/file,std::ios::binary);
            out.exceptions(std::ios::badbit|std::ios::failbit);
            out.write(reinterpret_cast<const char *>(bytes.data()),static_cast<std::streamsize>(bytes.size()));
            out.close();
        };
        std::ofstream trace(dst/"suffix-progress.txt");
        trace.exceptions(std::ios::badbit|std::ios::failbit);
        for(unsigned n=0;n<total;++n)
        {
            int side=-1,id=-1,type=-1,nt=-1;
            if(!(input>>side>>id>>type>>nt) || side<0 || side>1 || id<0 || id>=14 || nt<0 || nt>2)
                throw std::runtime_error("R1B suffix action parse");
            const auto * actor=restored.battleGetStackByID(restored.getActiveStackID());
            if(!actor || !actor->alive() || actor->unitId()!=static_cast<unsigned>(id)
                || static_cast<int>(actor->unitSide())!=side || restored.battleGetTacticDist()!=0)
                throw std::runtime_error("R1B suffix actor");
            BattleAction ba;
            ba.side=actor->unitSide();
            ba.stackNumber=actor->unitId();
            ba.actionType=BattleActionID(type);
            const auto hex0=BattleHex(0);
            if(ba.actionType!=BattleAction::makeWait(actor).actionType &&
               ba.actionType!=BattleAction::makeDefend(actor).actionType &&
               ba.actionType!=BattleAction::makeMove(actor,hex0).actionType &&
               ba.actionType!=BattleAction::makeMeleeAttack(actor,hex0,hex0).actionType &&
               ba.actionType!=BattleAction::makeRangedAttack(actor,hex0).actionType)
                throw std::runtime_error("R1B suffix unsupported action");
            for(int j=0;j<nt;++j)
            {
                int unit=-1000,hex=-1;
                if(!(input>>unit>>hex) || (unit!=-1000 && (unit<0 || unit>=14)) || hex<0 || hex>=187)
                    throw std::runtime_error("R1B suffix target");
                BattleAction::DestinationInfo t;
                t.unitValue=unit;t.hexValue=BattleHex(static_cast<si16>(hex));
                ba.target.push_back(t);
            }
            std::getline(input,line);
            if(!std::getline(input,line) || line!=ba.toString())throw std::runtime_error("R1B suffix exact action");
            trace<<n+1<<" "<<restored.getRound()<<" "<<id<<" "<<ba.toString()<<std::endl;
            const auto packs=localServer.applied;
            if(!handler.battles->actionsProcessor->makePlayerBattleAction(restored,restored.getSidePlayer(actor->unitSide()),ba)
                || handler.gameState().getBattle(bid)!=&restored || localServer.applied<=packs)
                throw std::runtime_error("R1B suffix rejected or missing packs");
            if(n==0)
            {
                std::string proof;
                write("root-post-battle.bin",checkpoint049SerializeBattle(restored));
                write("root-post-units.bin",checkpoint049SerializeUnits(restored,proof));
                write("root-post-randomizer.bin",capture());
            }
            const auto winner=restored.battleIsFinished();
            if(winner)
            {
                if(n+1!=total)throw std::runtime_error("R1B suffix premature terminal");
                std::ofstream terminal(dst/"suffix-terminal.txt");
                terminal.exceptions(std::ios::badbit|std::ios::failbit);
                terminal<<static_cast<int>(*winner)<<" 0\n";
                for(const auto * u:restored.battleGetStacksIf([](const CStack *){return true;}))
                    terminal<<u->unitId()<<":"<<static_cast<int>(u->unitSide())<<":"<<u->unitType()->getJsonKey()<<":"<<u->getCount()<<"@"<<u->getPosition().toInt()<<"\n";
                terminal.close();
                trace<<"TERMINAL "<<total<<" prefix_executed=0 packs="<<localServer.applied<<std::endl;
            }
            else
            {
                if(n+1==total)throw std::runtime_error("R1B suffix not terminal");
                handler.battles->flowProcessor->onActionMade(restored,ba,true);
                if(handler.gameState().getBattle(bid)!=&restored || handler.battles->resultProcessor->battleIsEnding(restored))
                    throw std::runtime_error("R1B suffix unsupported automatic terminal");
            }
        }
        if(input>>line)throw std::runtime_error("R1B suffix extra input");
    };

                checkpointR1BLoad(std::filesystem::path(roots)/name,dst,executeSuffix);
                std::string now;
                if(checkpoint049SerializeBattle(*battle)!=b ||
                   checkpoint049SerializeUnits(*battle,now)!=u || now!=proof ||
                   captureRng()!=r || checkpoint049DerivedProof(*battle)!=derived)
                    throw std::runtime_error("R1B bootstrap state changed");
                std::ofstream isolation(dst/"isolation.txt");
                isolation.exceptions(std::ios::failbit | std::ios::badbit);
                isolation<<"R1B_ORIGINAL_UNCHANGED prefix_executed=0\n";
                isolation.close();
            }
        }
    }
'''
def patch_header(s):
    if 'checkpointR1BSetLayout' in s:raise ValueError('already patched')
    return once(s,'\tBattleLayout getLayout() const override;','\tBattleLayout getLayout() const override;\n\tvoid checkpointR1BSetLayout(const BattleLayout & value);')
def patch_library(s):
    if 'checkpointR1BLoad' in s or 'checkpoint049SerializeBattle' not in s:raise ValueError('library stage')
    return '#include <filesystem>\n#include <fstream>\n'+s+'\n'+LIB
def patch_server(s):
    if 'VCMI_CHECKPOINT_R1B_ROOTS' in s or 'checkpoint049VerifyShadow' not in s:raise ValueError('server stage')
    s=once(s,C.FUNCTION,'DLL_LINKAGE void checkpointR1BLoad(const std::filesystem::path &,const std::filesystem::path &,const std::function<void(CGameState &, BattleInfo &, GameRandomizer &)> &);\n'+C.FUNCTION)
    return once(s,C.ACTION,PROBE+C.ACTION)
def main():
    p=argparse.ArgumentParser()
    p.add_argument('source',type=Path);p.add_argument('stage',type=Path);a=p.parse_args()
    hd='lib/battle/BattleInfo.h';lib='lib/battle/BattleInfo.cpp';srv='server/battles/BattleProcessor.cpp'
    for f,s in [(hd,patch_header((a.source/hd).read_text())),
                (lib,patch_library((a.stage/lib).read_text())),
                (srv,patch_server((a.stage/srv).read_text()))]:
        (a.stage/f).write_text(s)
if __name__=='__main__':main()
