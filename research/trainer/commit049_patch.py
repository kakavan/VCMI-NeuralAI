#!/usr/bin/env python3
"""R18 one native alternative action after synchronized same-round restore."""
import argparse
from pathlib import Path
SOURCE='const auto source = sequence049 - 1;'
RETURN='verify("returned", currentActive, battleBytes, unitBytes, rngBytes, unitProof, currentDerived);'
FLOW='\t\tflowProcessor->onActionMade(*battle, ba, result);'
CLIENT='\t\t\t\t\twrite("rewound-render.txt", "RENDERED 1\\n");'
COMMIT=r'''
				if(const auto * commitDir = std::getenv("VCMI_COMMIT049_DIR"); commitDir && sequence049 == 3)
				{
					const auto request = std::filesystem::path(commitDir) / "preview";
					const auto * actor = live->battleGetStackByID(sourceActive);
					if(!actor || source != 1 || currentRound != 1 || sourceActive != 6 || currentActive != 2
						|| ba.toString() != BattleAction::makeDefend(actor).toString()
						|| player != recordedActions049.at(1).first
						|| readText(request / "commit-request.txt") != "COMMIT 1 DEFEND\n"
						|| readText(request / "rewound-units.txt") != targetProof)
						throw std::runtime_error("049 commit request mismatch");
					try
					{
						apply(sourceRound, sourceActive, targetUnits, targetRng);
						verify("committed", sourceActive, targetBattle, targetUnits, targetRng, targetProof, targetDerived);
					}
					catch(...)
					{
						apply(currentRound, currentActive, unitBytes, rngBytes);
						verify("recovered", currentActive, battleBytes, unitBytes, rngBytes, unitProof, currentDerived);
						throw;
					}
					recordAction049 = true; // capture actual native post-action state
					text("commit-receipt.txt", "COMMITTED 3 TO 1\n");
				}
'''
NEXT=r'''
	if(std::getenv("VCMI_COMMIT049_DIR") && checkpoint049.filename() == "3")
	{
		if(!result || gameHandler->gameState().getBattle(battleID) != battle || resultProcessor->battleIsEnding(*battle))
			throw std::runtime_error("049 committed action did not continue");
		std::string proof;
		writeBlob("next-battle.bin", checkpoint049SerializeBattle(*battle));
		writeBlob("next-units.bin", checkpoint049SerializeUnits(*battle, proof));
		CMemorySerializer rng;
		rng.oser & *gameHandler->randomizer;
		writeBlob("next-randomizer.bin", rng.extractBuffer());
		std::ofstream out(checkpoint049 / "next.txt");
		out.exceptions(std::ios::badbit | std::ios::failbit);
		out << battle->getRound() << " " << battle->getActiveStackID() << "\n" << proof;
		out.close();
	}
'''
SEND=r'''
					if(std::getenv("VCMI_COMMIT049_DIR"))
					{
						const auto * historical = live->battleGetStackByID(first->actor);
						if(!historical || first->actor != 6 || current.actor != 2 || !historical->alive())
							throw std::runtime_error("049 commit actor scope");
						write("commit-request.txt", "COMMIT 1 DEFEND\n");
						cb->battleMakeUnitAction(battleID, BattleAction::makeDefend(historical));
						first.reset();
						return; // original human replay action must not be sent
					}
'''
def once(s,a,z):
    if s.count(a)!=1:raise ValueError('commit anchor: '+a)
    return s.replace(a,z,1)
def patch_server(s):
    if 'VCMI_COMMIT049_DIR' in s:raise ValueError('already patched')
    s=once(s,SOURCE,'const auto source = std::getenv("VCMI_COMMIT049_DIR") && sequence049 == 3 ? 1 : sequence049 - 1;')
    s=once(s,RETURN,RETURN+COMMIT)
    return once(s,FLOW,FLOW+'\n'+NEXT)
def patch_client(s):
    if 'VCMI_COMMIT049_DIR' in s:raise ValueError('already patched')
    return once(s,CLIENT,CLIENT+SEND)
def main():
    p=argparse.ArgumentParser();p.add_argument('stage',type=Path);a=p.parse_args()
    pairs=[(a.stage/'server/battles/BattleProcessor.cpp',patch_server),(a.stage/'client/CPlayerInterface.cpp',patch_client)]
    outputs=[(p,fn(p.read_text())) for p,fn in pairs]
    for p,s in outputs:p.write_text(s)
if __name__=='__main__':main()
