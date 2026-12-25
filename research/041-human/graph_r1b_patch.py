#!/usr/bin/env python3
"""R1B.3: compare live native MMAI graph with independent cold-world graph."""
import argparse
from pathlib import Path
BASE='AI/MMAI/BAI/v15/'
H=BASE+'state_v15.h';C=BASE+'state_v15.cpp';B=BASE+'BAI_v15.cpp'
def once(s,a,b):
    if s.count(a)!=1:raise ValueError('R1B graph anchor '+a[:120])
    return s.replace(a,b,1)
METHODS=r'''
	std::array<int,20> checkpointR1BHistory() const;
	void checkpointR1BActive(const CStack *, int, S15::CombatResult, const std::array<int,20> *);
'''
CPP=r'''
std::array<int,20> State::checkpointR1BHistory() const
{
    const auto v=ProcessAttackLogs(attackLogs);
    return {startStats.leftValue,startStats.leftHp,startStats.rightValue,startStats.rightHp,startStats.totalValue,startStats.totalHp,
            lastStats.leftValue,lastStats.leftHp,lastStats.rightValue,lastStats.rightHp,lastStats.totalValue,lastStats.totalHp,
            v.ldd,v.ldr,v.lvk,v.lvl,v.rdd,v.rdr,v.rvk,v.rvl};
}
void State::onActiveStack(const CStack * acstack, int round, S15::CombatResult result)
{
    checkpointR1BActive(acstack,round,result,nullptr);
}
void State::checkpointR1BActive(const CStack * acstack,int round,S15::CombatResult result,const std::array<int,20> * saved)
'''
DECL=r'''
#include "battle/BattleInfo.h"
#include <array>
#include <filesystem>
#include <fstream>
#include <functional>
#include <cstdlib>
class GameRandomizer;
class CGameState;
DLL_LINKAGE void checkpointR1BLoad(const std::filesystem::path &,const std::filesystem::path &,const std::function<void(CGameState &, BattleInfo &, GameRandomizer &)> &);
'''
HOOK=r'''
        const auto * r1bPath=std::getenv("VCMI_R1B_GRAPH_ROOT");
        bool prove=false;
        std::array<int,20> portable{};
        if(r1bPath)
        {
            const auto * side=std::getenv("VCMI_R1B_GRAPH_SIDE");
            const auto * serial=std::getenv("VCMI_R1B_GRAPH_SERIAL");
            if(!side || !serial)throw std::runtime_error("R1B graph selection absent");
            prove=static_cast<int>(state->side)==std::stoi(side) && getActionTotalCalls+1==std::stoi(serial);
            if(prove) portable=state->checkpointR1BHistory();
        }
        state->onActiveStack(astack, roundcounter);
        if(prove)
        {
            const auto * outpath=std::getenv("VCMI_R1B_GRAPH_OUT");
            if(!outpath)throw std::runtime_error("R1B graph output absent");
            const std::filesystem::path out(outpath);
            if(std::filesystem::exists(out/"history.txt"))throw std::runtime_error("R1B graph duplicate root");
            {
                std::ofstream f(out/"history.txt");
                f.exceptions(std::ios::failbit | std::ios::badbit);
                f<<static_cast<int>(state->side)<<" "<<getActionTotalCalls+1<<" "<<roundcounter<<" "<<astack->unitId()<<"\n";
                for(int v:portable)f<<v<<" ";
                f<<"\n";f.close();
            }
            std::array<int,20> read{};
            {
                std::ifstream f(out/"history.txt");
                int side,serial,round,actor;
                if(!(f>>side>>serial>>round>>actor) || side!=static_cast<int>(state->side) ||
                   serial!=getActionTotalCalls+1 || round!=roundcounter || actor!=static_cast<int>(astack->unitId()))
                    throw std::runtime_error("R1B graph history identity");
                for(auto & v:read)if(!(f>>v))throw std::runtime_error("R1B graph history parse");
                std::string extra;
                if(f>>extra || read!=portable)throw std::runtime_error("R1B graph history mismatch");
            }
            checkpointR1BLoad(std::filesystem::path(r1bPath),out,[&](CGameState &,BattleInfo & restored,GameRandomizer &)
            {
                const auto * actor=restored.battleGetStackByID(restored.getActiveStackID());
                if(!actor || actor->unitId()!=astack->unitId() || actor->unitSide()!=state->side)
                    throw std::runtime_error("R1B graph restored actor");
                CPlayerBattleCallback local(&restored,restored.getSidePlayer(actor->unitSide()));
                State cold(version,state->colorname,local);
                cold.checkpointR1BActive(actor,roundcounter,S15::CombatResult::NONE,&read);
                const auto & x=*state->G;
                const auto & y=*cold.G;
                using ET=S15::Graph::ElementType;
                unsigned nodes=0,edges=0;
                for(int i=0;i<static_cast<int>(ET::_count);++i)
                {
                    const auto t=static_cast<ET>(i);
                    if(i<5)
                    {
                        const auto a=x.getNodes(t),b=y.getNodes(t);
                        if(a.size()!=b.size())throw std::runtime_error("R1B graph node count "+std::to_string(i));
                        for(size_t j=0;j<a.size();++j)
                            if(a[j]->getType()!=b[j]->getType() || a[j]->rawAttributes()!=b[j]->rawAttributes())
                                throw std::runtime_error("R1B graph node attributes "+std::to_string(i)+":"+std::to_string(j));
                        nodes+=a.size();
                    }
                    else
                    {
                        const auto a=x.getEdges(t),b=y.getEdges(t);
                        if(a.size()!=b.size())throw std::runtime_error("R1B graph edge count "+std::to_string(i));
                        for(size_t j=0;j<a.size();++j)
                        {
                            const auto p=a[j]->endpoints(),q=b[j]->endpoints();
                            if(a[j]->getType()!=b[j]->getType() || a[j]->rawAttributes()!=b[j]->rawAttributes() ||
                               p.first->getType()!=q.first->getType() || p.second->getType()!=q.second->getType() ||
                               x.getNodeIndex(p.first)!=y.getNodeIndex(q.first) || x.getNodeIndex(p.second)!=y.getNodeIndex(q.second))
                                throw std::runtime_error("R1B graph edge attributes "+std::to_string(i)+":"+std::to_string(j));
                        }
                        edges+=a.size();
                    }
                }
                const auto legal=x.getActiveActionIds();
                if(legal.empty() || legal!=y.getActiveActionIds())throw std::runtime_error("R1B graph legal ids");
                std::ofstream commands(out/"legal-actions.txt");
                commands.exceptions(std::ios::failbit | std::ios::badbit);
                for(auto id:legal)
                {
                    auto a=ToBattleAction(*battle,state->G->getById<N::Action>(id),astack);
                    auto b=ToBattleAction(local,cold.G->getById<N::Action>(id),actor);
                    if(a.toString()!=b.toString())throw std::runtime_error("R1B graph native mapping "+std::to_string(id));
                    commands<<id<<" "<<b.toString()<<"\n";
                }
                commands.close();
                std::ofstream f(out/"graph-proof.txt");
                f.exceptions(std::ios::failbit | std::ios::badbit);
                f<<"R1B_GRAPH_MATCH "<<nodes<<" "<<edges<<" "<<legal.size()<<"\n";
                f.close();
            });
        }
'''
def transform_header(s):
    if 'checkpointR1BHistory' in s:raise ValueError('already patched history')
    return '#include <array>\n'+once(s,'\tvoid onBattleStacksAttacked(const std::vector<BattleStackAttacked> & bsa);',METHODS+'\tvoid onBattleStacksAttacked(const std::vector<BattleStackAttacked> & bsa);')
def transform_cpp(s):
    s=once(s,'void State::onActiveStack(const CStack * acstack, int round, S15::CombatResult result)\n',CPP)
    return once(s,'\tconst auto logdata = ProcessAttackLogs(attackLogs);',r'''
    if(saved)
    {
        startStats={(*saved)[0],(*saved)[1],(*saved)[2],(*saved)[3],(*saved)[4],(*saved)[5]};
        lastStats={(*saved)[6],(*saved)[7],(*saved)[8],(*saved)[9],(*saved)[10],(*saved)[11]};
    }
    const auto logdata=saved?AttackLogAggregateData{(*saved)[12],(*saved)[13],(*saved)[14],(*saved)[15],
        (*saved)[16],(*saved)[17],(*saved)[18],(*saved)[19]}:ProcessAttackLogs(attackLogs);''')
def transform_bai(s):
    anchor='\tif(CastleNative::enabled())\n\t{\n\t\tstate->onActiveStack(astack, roundcounter);'
    return DECL+once(s,anchor,'\tif(CastleNative::enabled())\n\t{\n'+HOOK)
def main():
    p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('stage',type=Path);a=p.parse_args()
    changes={H:transform_header((a.source/H).read_text()),C:transform_cpp((a.source/C).read_text()),B:transform_bai((a.stage/B).read_text())}
    for path,s in changes.items():
        dest=a.stage/path;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_text(s)
if __name__=='__main__':main()
