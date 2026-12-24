#!/usr/bin/env python3
"""R26.1 fixed-pair MMAI history restoration. Keep graph verification enabled."""
import argparse
from pathlib import Path
ANCHOR='\tif(CastleNative::enabled())\n\t{\n\t\tstate->onActiveStack(astack, roundcounter);'
NORMAL='\tstate->onActiveStack(astack, roundcounter);'
HOOK=r'''
	if(const auto * folder = std::getenv("VCMI_CROSSCOMMIT049_DIR"))
	{
		// The fifth original AI request is action 10; the sixteenth is
		// the same decision after the committed rewind of action 34 to 9.
		struct History049
		{
			const BAI * owner;
			int round;
			State::GlobalStats start, last;
			std::vector<AttackLog> attacks;
			bool morale;
			ActionPtr previous;
		};
		static unsigned calls = 0;
		static std::optional<History049> history;
		++calls;
		if(calls == 5)
		{
			if(history || roundcounter != 1 || battle->battleGetRound() != 1 || astack->unitId()!=8)
				throw std::runtime_error("049 MMAI historical root mismatch");
			history.emplace(History049{this,roundcounter,state->startStats,state->lastStats,
				state->attackLogs,state->isMorale,lastAction});
		}
		if(calls == 16)
		{
			const std::string base(folder);
			std::ifstream receipt(base+"/live/34/commit-receipt.txt");
			std::string line;
			if(!history || history->owner!=this || !(std::getline(receipt,line)) || line!="COMMITTED 34 TO 9"
				|| roundcounter!=3 || battle->battleGetRound()!=1 || astack->unitId()!=8)
				throw std::runtime_error("049 MMAI rewind receipt or root mismatch");
			roundcounter=history->round;
			state->startStats=history->start;
			state->lastStats=history->last;
			// AttackLog has const fields; copy-construct, then swap.
			auto restored=history->attacks;
			state->attackLogs.swap(restored);
			state->isMorale=history->morale;
			lastAction=history->previous;
			std::ofstream out(base+"/mma-history.txt");
			out.exceptions(std::ios::badbit | std::ios::failbit);
			out << "MMAI_HISTORY049_MATCH 5 16 round=1 actor=8\n";
			out.close();
			history.reset();
		}
	}
'''
def patch(s):
    if s.count(ANCHOR)!=1 or 'MMAI_HISTORY049_MATCH' in s:
        raise ValueError('MMAI CastleNative action boundary')
    replacement=ANCHOR.removesuffix('\t\tstate->onActiveStack(astack, roundcounter);')+'\n'.join('\t'+line if line else line for line in HOOK.split('\n'))+'\t\tstate->onActiveStack(astack, roundcounter);'
    return '#include <cstdlib>\n#include <fstream>\n#include <optional>\n'+s.replace(ANCHOR,replacement,1)
def main():
    a=argparse.ArgumentParser();a.add_argument('source',type=Path);a.add_argument('output',type=Path);p=a.parse_args()
    p.output.parent.mkdir(parents=True,exist_ok=True)
    p.output.write_text(patch(p.source.read_text()))
if __name__=='__main__':main()
