#!/usr/bin/env python3
"""R1A: reconstruct a detached native root, execute one actual action and compare."""
import argparse
from pathlib import Path
import checkpoint049_patch as C

def once(s,a,b):
    if s.count(a)!=1: raise ValueError('capture anchor: '+a[:120])
    return s.replace(a,b,1)

def patch_server(s):
    x=C.CAPTURE
    start=x.index('\t\tif(sequence049 == 1 || sequence049 == 17')
    end=x.index('\t\tstd::ofstream meta',start)
    probe=x[start:end]
    shadow=probe[:probe.index('\t\t\tauto worldBytes =')]
    shadow=once(shadow,'if(sequence049 == 1 || sequence049 == 17 || sequence049 == 32 || sequence049 == 33 || sequence049 == 72)','if(true)')
    shadow+=r'''
            auto execute = [&](CGameState & shadowWorld, GameRandomizer & restoredRng)
            {
                const auto shadowLog=(checkpoint049/"shadow-actions.txt").string();
                Checkpoint049LogScope logScope(shadowLog.c_str());
                Checkpoint049LocalServer localServer(shadowWorld);
                auto borrowed=std::shared_ptr<CGameState>(&shadowWorld, [](CGameState *){});
                CGameHandler handler(localServer, borrowed);
                CMemorySerializer rr(rngBytes);
                rr.iser & *handler.randomizer;
                if(!rr.isFullyRead() || captureRandomizer(*handler.randomizer)!=rngBytes)
                    throw std::runtime_error("R1A shadow RNG load");
                const auto * restored=handler.gameState().getBattle(battleID);
                if(!restored || restored==battle || restored->getActiveStackID()!=battle->getActiveStackID())
                    throw std::runtime_error("R1A shadow actor");
                if(!handler.battles->actionsProcessor->makePlayerBattleAction(*restored,player,ba))
                    throw std::runtime_error("R1A shadow action rejected");
                if(handler.gameState().getBattle(battleID)!=restored || !localServer.applied)
                    throw std::runtime_error("R1A unsupported action resolution");
                std::string proof;
                shadowBattle049=checkpoint049SerializeBattle(*restored);
                shadowUnits049=checkpoint049SerializeUnits(*restored,proof);
                shadowRng049=captureRandomizer(*handler.randomizer);
                writeBlob("shadow-post-battle.bin",shadowBattle049);
                writeBlob("shadow-post-units.bin",shadowUnits049);
                writeBlob("shadow-post-randomizer.bin",shadowRng049);
            };
            auto worldBytes=checkpoint049VerifyShadow(world,*battle,battleBytes,unitBytes,inspectOriginal,
                nullptr,unitProof,derived,rngBytes,execute);
            inspectOriginal("after_destroy");
            if(originalChanged) throw std::runtime_error("R1A live state changed");
            writeBlob("world.bin",worldBytes);
            std::ofstream proof(checkpoint049/"derived.txt");
            proof.exceptions(std::ios::badbit | std::ios::failbit);
            proof << derived;
            proof.close();
        }
'''
    x=x[:start]+shadow+x[end:]
    x=once(x,'\tbool recordAction049 = false;','\tstd::vector<std::byte> shadowBattle049,shadowUnits049,shadowRng049;')
    x=once(x,'\tstatic std::map<unsigned, std::pair<PlayerColor, BattleAction>> recordedActions049;','')
    x=once(x,'if(const auto * directory = std::getenv("VCMI_CHECKPOINT049_DIR"))','if(const auto * directory = std::getenv("VCMI_CHECKPOINT_SEARCH_DIR"))')
    x=once(x,'\t\tstatic unsigned sequence049 = 0;','''        static unsigned sequence049 = 0;
        const auto * stepText=std::getenv("VCMI_CHECKPOINT_SEARCH_STEP");
        if(!stepText) throw std::runtime_error("R1A missing step");
        const auto wanted=std::stoul(stepText);
        if(!wanted) throw std::runtime_error("R1A zero step");
        ++sequence049;
        if(sequence049==wanted)
        {''')
    x=once(x,'checkpoint049 = base / std::to_string(++sequence049);','checkpoint049 = base / std::to_string(sequence049);')
    a=x.index('\t\trecordAction049 =')
    b=x.index('\t\tif(!std::filesystem::create_directory',a)
    x=x[:a]+x[b:]
    x=once(x,'\t\tmeta.close();\n\t}','\t\tmeta.close();\n        }\n\t}')
    after=r'''
    if(!checkpoint049.empty())
    {
        if(!result || gameHandler->gameState().getBattle(battleID)!=battle)
            throw std::runtime_error("R1A native action rejected");
        std::string proof;
        const auto b=checkpoint049SerializeBattle(*battle);
        const auto u=checkpoint049SerializeUnits(*battle,proof);
        CMemorySerializer rr;
        rr.oser & *gameHandler->randomizer;
        const auto rng=rr.extractBuffer();
        writeBlob("post-battle.bin",b);
        writeBlob("post-units.bin",u);
        writeBlob("post-randomizer.bin",rng);
        if(b!=shadowBattle049 || u!=shadowUnits049 || rng!=shadowRng049)
            throw std::runtime_error("R1A shadow/native post-action mismatch");
        std::ofstream out(checkpoint049/"accepted.txt");
        out.exceptions(std::ios::badbit | std::ios::failbit);
        out << "R1A_MATCH\n";
        out.close();
    }
'''
    s=C.patch(s)
    s=once(s,C.CAPTURE,x)
    s=once(s,C.AFTER,after)
    return s

def main():
    p=argparse.ArgumentParser()
    p.add_argument('source',type=Path);p.add_argument('stage',type=Path)
    a=p.parse_args()
    path='server/battles/BattleProcessor.cpp'
    target=a.stage/path
    target.write_text(patch_server(target.read_text()))
    lib='lib/battle/BattleInfo.cpp'
    target=a.stage/lib;target.parent.mkdir(parents=True,exist_ok=True)
    target.write_text(C.patch_library((a.source/lib).read_text()))
if __name__=='__main__':main()
