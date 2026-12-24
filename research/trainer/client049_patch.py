#!/usr/bin/env python3
"""Read-only client observations at native human decision boundaries."""
import argparse
from pathlib import Path
ANCHOR='\tif(const auto * replay = std::getenv("VCMI_REPLAY042_HUMAN"))'
HOOK=r'''
	if(const auto * proofPath = std::getenv("VCMI_CLIENT049_PROOF"))
	{
		const auto battle = cb->getBattle(battleID);
		std::ofstream out(proofPath, std::ios::app);
		out.exceptions(std::ios::badbit | std::ios::failbit);
		out << battle->battleGetRound() << " " << stack->unitId();
		for(const auto * unit : battle->battleGetStacksIf([](const CStack *){ return true; }))
			out << " | " << unit->unitId() << " " << static_cast<int>(unit->unitSide())
				<< " " << unit->getCount() << " " << unit->getPosition().toInt()
				<< " " << unit->getFirstHPleft() << " " << unit->getAvailableHealth();
		out << std::endl;
	}
'''
def patch(source):
    if source.count(ANCHOR)!=1 or 'VCMI_CLIENT049_PROOF' in source:
        raise ValueError('client proof anchor mismatch')
    return source.replace(ANCHOR,HOOK+ANCHOR,1)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
    with a.output.open('x') as out:out.write(patch(a.source.read_text()))
