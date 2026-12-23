/* Native Castle pilot: export the exact engine graph to the local Python controller.
 * Only enabled by VCMI_CASTLE_NATIVE in the dedicated trainer process. */
#pragma once
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <limits>
#include <locale>
#include <thread>
#include <chrono>
#include <algorithm>
#include <stdexcept>
#include <string>
#include <vector>
#include "BAI/v15/state_v15.h"
#include "BAI/v15/graph/nodes/unit_v15.h"
#include "schema/v15/constants.h"

namespace MMAI::BAI::V15::CastleNative
{
namespace fs = std::filesystem;
namespace S = MMAI::Schema::V15;
using ET = S::Graph::ElementType;

inline bool enabled() { return std::getenv("VCMI_CASTLE_NATIVE") != nullptr; }
inline void need(bool ok, const char * msg) { if(!ok) throw std::runtime_error(msg); }

template<class Range>
void array(std::ostream & out, const Range & v)
{
    out << '[';
    bool first = true;
    for(const auto & x : v) { if(!first) out << ','; first=false; out << x; }
    out << ']';
}

inline const char * name(ET t)
{
    for(const auto & [type, n, size] : S::NODE_TYPES)
        if(type == t) return n;
    throw std::runtime_error("Castle unknown node type");
}

inline int choose(const State & state, int serial, const std::string & render)
{
    need(state.side == BattleSide::RIGHT_SIDE, "Castle expects defender AI");
    const auto dir = fs::path(std::getenv("VCMI_CASTLE_NATIVE"));
    const auto key = std::to_string(serial);
    const auto req = dir / ("request-" + key + ".json");
    const auto tmp = dir / ("request-" + key + ".tmp");
    const auto reply = dir / ("reply-" + key + ".txt");
    need(!fs::exists(req) && !fs::exists(reply), "Castle duplicate native request");
    {
        std::ofstream out(dir / ("render-" + key + ".txt"));
        out.exceptions(std::ios::badbit | std::ios::failbit);
        out << render;
    }
    const auto * g = state.supdata->getGraph();
    const auto ids = g->getActiveActionIds();
    need(!ids.empty(), "Castle no active actions");
    {
        std::ofstream out(tmp);
        out.exceptions(std::ios::badbit | std::ios::failbit);
        out.imbue(std::locale::classic());
        out << std::setprecision(std::numeric_limits<float>::max_digits10);
        out << "{\"serial\":" << serial << ",\"side\":1,\"round\":"
            << g->getNodes(ET::NODE_GLOBAL).at(0)->rawAttributes().at(static_cast<int>(S::Graph::NodeAttributes::Global::BATTLE_ROUND))
            << ",\"start_total\":" << state.startStats.totalValue << ",\"creature_values\":[";
        for(int i=0;i<7;++i) {
            if(i) out << ',';
            out << Graph::Nodes::Unit::GetValue(CreatureID(2*i+1).toCreature());
        }
        out << "],\"values\":[";
        using PA=S::Graph::NodeAttributes::Player;
        int values[2]={-1,-1};
        for(auto * p:g->getNodes(ET::NODE_PLAYER)) {
            const auto v=p->rawAttributes();
            const auto side=v.at(static_cast<int>(PA::BATTLE_SIDE));
            need(side==0 || side==1,"Castle player side");
            values[side]=v.at(static_cast<int>(PA::ARMY_VALUE_NOW_REL0));
        }
        out << values[0] << ',' << values[1] << "],\"action_types\":{";
        bool first=true;
        for(auto a:ids) {
            if(!first) out << ',';
            first=false;
            out << '"' << a << "\":" << g->getNode(ET::NODE_ACTION,a)->rawAttributes().at(static_cast<int>(S::Graph::NodeAttributes::Action::ACTION_TYPE));
        }
        out << "},\"graph\":{\"active_action_ids\":";
        array(out,ids);
        out << ",\"nodes\":{";
        first=true;
        for(const auto & [type,n,size]:S::NODE_TYPES) {
            if(!first) out << ',';
            first=false;
            out << '"' << n << "\":[";
            bool inner=true;
            for(const auto * node:g->getNodes(type)) {
                if(!inner) out << ',';
                inner=false;
                std::vector<float> v(size,0);
                need(node->encode(std::span<float>(v))==size,"Castle node width");
                array(out,v);
            }
            out << ']';
        }
        out << "},\"edges\":{";
        first=true;
        for(const auto & [type,rel,ends,size]:S::EDGE_TYPES) {
            const auto edges=g->getEdges(type);
            if(!first) out << ',';
            first=false;
            out << "\"('" << name(ends.first) << "', '" << rel << "', '" << name(ends.second) << "')\":{\"index\":[";
            std::vector<int64_t> src,dst;
            for(const auto * edge:edges) {
                auto [a,b]=edge->endpoints();
                src.push_back(g->getNodeIndex(a));dst.push_back(g->getNodeIndex(b));
            }
            array(out,src);out << ',';array(out,dst);
            out << "],\"attrs\":[";
            bool inner=true;
            for(const auto * edge:edges) {
                if(!inner) out << ',';
                inner=false;
                std::vector<float> v(size,0);
                if(size) need(edge->encode(std::span<float>(v))==size,"Castle edge width");
                array(out,v);
            }
            out << "]}";
        }
        out << "}}}";
    }
    fs::rename(tmp,req);
    auto until=std::chrono::steady_clock::now()+std::chrono::seconds(60);
    while(!fs::exists(reply)) {
        need(!fs::exists(dir/"ERROR"),"Castle Python controller rejected state");
        need(std::chrono::steady_clock::now()<until,"Castle Python controller timeout");
        std::this_thread::sleep_for(std::chrono::milliseconds(20));
    }
    int result=-1;
    std::ifstream in(reply);
    need(bool(in>>result),"Castle malformed response");
    need(std::find(ids.begin(),ids.end(),result)!=ids.end(),"Castle illegal response");
    return result;
}
}
