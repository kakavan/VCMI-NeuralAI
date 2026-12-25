#!/usr/bin/env python3
"""Native private-world reseed: reuse tested Gym053 R2 RNG implementation, not its hooks."""
import argparse, hashlib, json
from pathlib import Path
from graph_r1b_patch import once

FILES=('lib/CRandomGenerator.h','lib/callback/GameRandomizer.h',
       'lib/callback/GameRandomizer.cpp','lib/battle/BattleInfo.cpp',
       'server/battles/BattleActionProcessor.cpp')
SERVER='server/battles/BattleProcessor.cpp'
HERE=Path(__file__).resolve().parent
GYM=HERE.parent/'053-gym-reseed'

def transform(src,stage):
    first=json.loads((GYM/'edits053.json').read_text())
    second=json.loads((GYM/'edits053r2.json').read_text())
    def content(rel):
        p=stage/rel
        return (p if p.exists() else src/rel).read_text()
    out={}
    for rel in FILES:
        s=content(rel)
        if rel.endswith('BattleActionProcessor.cpp'):
            # Draw attribution only: NEVER install Gym's global action-boundary hook.
            edits=second[rel]['edits'][:1]
        else:
            edits=first.get(rel,{}).get('edits',[])+second.get(rel,{}).get('edits',[])
        for old,new in edits:
            s=once(s,old,new)
        s=s.replace('player_action_and_acting_unit_morale','private_root_action_and_flow')
        out[rel]=s
    s=content(SERVER)
    include='#include "../../lib/callback/GameRandomizer.h"'
    if include not in s:
        s=include+'\n'+s
    anchor='            const auto packs=localServer.applied;\n            if(!handler.battles->actionsProcessor->makePlayerBattleAction'
    s=once(s,anchor,r'''            bool rootReseed=false;
            if(n==1)
            {
                std::string preProof,postProof;
                const auto preBattle=checkpoint049SerializeBattle(restored);
                const auto preUnits=checkpoint049SerializeUnits(restored,preProof);
                if(capture()!=initialRng)throw std::runtime_error("R1C RNG changed before root");
                write("pre-reseed-battle.bin",preBattle);
                write("pre-reseed-units.bin",preUnits);
                rootReseed=CastleReseed053::begin(*handler.randomizer,static_cast<int>(actor->unitSide()),ba.isUnitAction());
                if(rootReseed!=(std::getenv("CASTLE_RESEED_REQUEST")!=nullptr))
                    throw std::runtime_error("R1C missing or unexpected reseed");
                if(checkpoint049SerializeBattle(restored)!=preBattle ||
                   checkpoint049SerializeUnits(restored,postProof)!=preUnits || postProof!=preProof)
                    throw std::runtime_error("R1C reseed changed battle or units");
                const auto after=capture();
                if((after!=initialRng)!=rootReseed)throw std::runtime_error("R1C RNG state invariant");
                write("pre-action-randomizer.bin",after);
            }
            const auto packs=localServer.applied;
            if(!handler.battles->actionsProcessor->makePlayerBattleAction''')
    s=once(s,'            if(n==1)\n            {\n                std::string proof;',
           '            if(n==1)\n            {\n                if(rootReseed)CastleReseed053::afterAction();\n                std::string proof;')
    s=once(s,'            if(const auto winner=restored.battleIsFinished())\n            {\n                std::ofstream terminal',
           '            if(const auto winner=restored.battleIsFinished())\n            {\n                if(rootReseed)CastleReseed053::finish(true);\n                std::ofstream terminal')
    s=once(s,'            handler.battles->flowProcessor->onActionMade(restored,ba,true);\n            if(handler.gameState()',
           '            handler.battles->flowProcessor->onActionMade(restored,ba,true);\n            if(rootReseed)CastleReseed053::finish(true);\n            if(handler.gameState()')
    out[SERVER]=s
    return out

def main():
    p=argparse.ArgumentParser()
    p.add_argument('source',type=Path);p.add_argument('stage',type=Path);a=p.parse_args()
    result=transform(a.source,a.stage) # all anchors must pass before any write
    for rel,s in result.items():
        dest=a.stage/rel
        dest.parent.mkdir(parents=True,exist_ok=True)
        dest.write_text(s)
        print('R1C_PATCH',rel,hashlib.sha256(dest.read_bytes()).hexdigest(),flush=True)
if __name__=='__main__':main()
