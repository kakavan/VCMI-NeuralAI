#!/usr/bin/env python3
"""R24: fixed same-round preview across ordinary stack death."""
import argparse
from pathlib import Path
def once(s,a,b):
    if s.count(a)!=1:raise ValueError('corpse patch anchor: '+a)
    return s.replace(a,b,1)
def patch_client(s):
    if 'CLIENT_CORPSE_MATCH' in s:raise ValueError('already patched')
    s=once(s,'if(++prompt <= 2)','if(++prompt >= 5 && prompt <= 6)')
    s=once(s,'if(prompt == 1)','if(prompt == 5)')
    s=once(s,'if(!unit->alive())\n\t\t\t\t\t\tthrow std::runtime_error("049 preview requires living stacks");',
           'if(unit->isGhost() || (!unit->alive() && unit->unitId() != 1))\n\t\t\t\t\t\tthrow std::runtime_error("049 corpse preview unsupported stack");')
    s=once(s,'const auto current = capture();','const auto current = capture();\n\t\t\tconst auto * marksmen = live->battleGetStackByID(1, false);\n\t\t\tif(!marksmen || marksmen->alive() != (prompt == 5))\n\t\t\t\tthrow std::runtime_error("049 expected marksmen death boundary");')
    return once(s,'CLIENT_PREVIEW_MATCH 1 3','CLIENT_CORPSE_MATCH 9 11')
def patch_stacks(s):
    if '049 corpse animation mismatch' in s:raise ValueError('already patched')
    s=once(s,'if(!unit->alive() || unit->initialPosition < 0 || anim->isMoving() || anim->isDeadOrDying())',
           'if(unit->isGhost() || (!unit->alive() && unit->unitId()!=1) || unit->initialPosition < 0 || anim->isMoving() || anim->isDying())')
    s=once(s,'auto & anim = stackAnimation.at(id);\n\t\tanim->pos.x = coords.x;',
           'auto & anim = stackAnimation.at(id);\n\t\t// Change only settled ordinary creature sprites, never play death/resurrection effects.\n\t\tif(unit->alive() && anim->isDead()) anim->setType(ECreatureAnimType::HOLDING);\n\t\tif(!unit->alive() && !anim->isDead()) anim->setType(ECreatureAnimType::DEAD);\n\t\tif(anim->isDead() == unit->alive()) throw std::runtime_error("049 corpse animation mismatch");\n\t\tanim->pos.x = coords.x;')
    return once(s,'<< " " << facingRight(unit) << "\\n";',
                '<< " " << facingRight(unit) << " " << anim->isDead() << " " << stackNeedsAmountBox(unit) << "\\n";')
def main():
    p=argparse.ArgumentParser();p.add_argument('stage',type=Path);a=p.parse_args()
    pairs=[(a.stage/'client/CPlayerInterface.cpp',patch_client),(a.stage/'client/battle/BattleStacksController.cpp',patch_stacks)]
    outputs=[(p,fn(p.read_text())) for p,fn in pairs]
    for p,s in outputs:p.write_text(s)
if __name__=='__main__':main()
