#!/usr/bin/env python3
"""R26 cross-round commit of a known root, followed by its original action."""
import argparse
from pathlib import Path
from live049_patch import SERVER, ANCHOR, DECL
from commit049_patch import FLOW, CLIENT, NEXT
from viewround049_patch import DECL as VIEW_DECL

def once(s,a,b):
    if s.count(a)!=1:raise ValueError('crosscommit anchor: '+a)
    return s.replace(a,b,1)

def cross_server():
    s=SERVER
    s=once(s,'liveDir && sequence049 <= 3','liveDir && std::getenv("VCMI_CROSSCOMMIT049_DIR") && (sequence049 == 9 || sequence049 == 34)')
    s=once(s,'if(sequence049 > 1)','static ViewBonusBytes049 sourceBonuses;\n\t\t\tconst auto currentBonuses = checkpoint049CaptureBonusLists(*live);\n\t\t\tif(sequence049 == 9) sourceBonuses = currentBonuses;\n\t\t\tif(sequence049 == 34)')
    s=once(s,'const auto source = sequence049 - 1;','const auto source = 9;')
    s=once(s,'sourceRound != currentRound','sourceRound != 1 || currentRound != 3 || sourceActive != 1 || currentActive != 6')
    s=once(s,'checkpoint049LoadLiveUnits(*live, rnd, active, unitsData);','checkpoint049ApplyViewRound(*live, rnd, active, unitsData, rnd == sourceRound ? sourceBonuses : currentBonuses);')
    s=once(s,'live->getRound() == currentRound','live->getRound() == (active == sourceActive ? sourceRound : currentRound)')
    start=s.index('\t\t\t\t// Reject differences in static battle serialization')
    end=s.index('\t\t\t\ttry\n\t\t\t\t{\n\t\t\t\t\tapply(sourceRound',start)
    s=s[:start]+r'''
				const auto request = std::filesystem::path(std::getenv("VCMI_CROSSCOMMIT049_DIR")) / "preview";
				if(sourceBonuses.size()!=15 || player != recordedActions049.at(9).first
					|| ba.toString() != recordedActions049.at(9).second.toString()
					|| readText(request / "commit-request.txt") != "COMMIT 9 MELEE\n"
					|| readText(request / "rewound-units.txt") != targetProof
					|| readText(request / "rewound-round.txt") != "1\n")
					throw std::runtime_error("049 crosscommit request mismatch");
'''+s[end:]
    s=once(s,'text("receipt.txt", "LIVE_MATCH " + std::to_string(source) + " " + std::to_string(sequence049) + "\\n");',r'''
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
				recordAction049 = true;
				text("commit-receipt.txt", "COMMITTED 34 TO 9\n");
''')
    return s

def patch_server(s):
    if 'VCMI_CROSSCOMMIT049_DIR' in s:raise ValueError('already patched')
    s=once(s,DECL,DECL+'\n'+VIEW_DECL)
    s=once(s,ANCHOR,ANCHOR+cross_server())
    s=once(s,'recordAction049 = sequence049 == 1 || sequence049 == 17 || sequence049 == 32 || sequence049 == 33;',
             'recordAction049 = sequence049 == 1 || sequence049 == 17 || sequence049 == 32 || sequence049 == 33 || (std::getenv("VCMI_CROSSCOMMIT049_DIR") && sequence049 == 9);')
    next_code=NEXT.replace('VCMI_COMMIT049_DIR','VCMI_CROSSCOMMIT049_DIR').replace('filename() == "3"','filename() == "34"')
    return once(s,FLOW,FLOW+'\n'+next_code)

SEND=r'''
					if(std::getenv("VCMI_CROSSCOMMIT049_DIR"))
					{
						const auto * historical = live->battleGetStackByID(first->actor);
						if(!historical || first->actor != 1 || current.actor != 6
							|| first->round != 1 || current.round != 3 || !historical->alive())
							throw std::runtime_error("049 crosscommit actor scope");
						write("commit-request.txt", "COMMIT 9 MELEE\n");
						cb->battleMakeUnitAction(battleID, BattleAction::makeMeleeAttack(historical, BattleHex(static_cast<si16>(19)), BattleHex(static_cast<si16>(35))));
						first.reset();
						return;
					}
'''
def patch_client(s):
    if 'VCMI_CROSSCOMMIT049_DIR' in s:raise ValueError('already patched')
    return once(s,CLIENT,CLIENT+SEND)

def main():
    p=argparse.ArgumentParser();p.add_argument('stage',type=Path);a=p.parse_args()
    pairs=[(a.stage/'server/battles/BattleProcessor.cpp',patch_server),(a.stage/'client/CPlayerInterface.cpp',patch_client)]
    changed=[(path,fn(path.read_text())) for path,fn in pairs]
    for path,s in changed:path.write_text(s)
if __name__=='__main__':main()
