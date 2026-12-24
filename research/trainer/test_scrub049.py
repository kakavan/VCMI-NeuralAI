import unittest
from scrub049_patch import patch_client,patch_engine,patch_dispatch,DISPATCH,BLOCKED,ROUTE
from preview049_patch import patch_client as pc,CLIENT
from corpse049_patch import patch_client as cc
from viewround049_patch import patch_client as vc
from scrub049 import audit
from pathlib import Path
import tempfile
class Tests(unittest.TestCase):
    def test_patch(self):
        src=vc(cc(pc('#include "CPlayerInterface.h"\n'+CLIENT)))
        out=patch_client(src)
        self.assertIn('if(++prompt <= 19)',out)
        self.assertIn('history.at(next-1)',out)
        self.assertNotIn('first.reset()',out)
        self.assertNotIn('expected marksmen death boundary',out)
        self.assertIn('verify(current);',out)
        self.assertIn('cursor != 19 || !visitedOlder',out)
        with self.assertRaises(ValueError):patch_client(out)
        self.assertIn('requested > 64',patch_engine('requested > 2'))
        dispatcher='#include "StdInc.h"\n'+DISPATCH+'\n}\n'+'\n'.join(x+'\n{\n}' for x in BLOCKED)
        self.assertIn('wheel-phase.txt',patch_dispatch(dispatcher))
    def test_audit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);snap=root/'snap';out=root/'out';out.mkdir()
            steps=list(range(1,20));steps[4]=9;steps[-1]=34
            # 19 distinct, strictly increasing roots with the two pinned anchors.
            steps=[1,3,5,7,9,11,13,15,16,17,19,21,23,25,27,29,31,32,34]
            for i,step in enumerate(steps,1):
                rnd=1+(i>8)+(i>17)
                actor=(i-1)%7
                s=snap/str(step);s.mkdir(parents=True)
                proof=''.join(f'{u} {u//7} 10 {u} 10 100\n' for u in range(14))
                (s/'units.txt').write_text(proof);(s/'before.txt').write_text(f'{rnd} {actor}\n')
                def group(label):
                    (out/(label+'-units.txt')).write_text(proof)
                    (out/(label+'-round.txt')).write_text(f'{rnd}\n')
                    (out/(label+'-active.txt')).write_text(f'{actor}\n')
                    (out/(label+'-state.txt')).write_text('BATTLE UNITS BONUSES DERIVED MATCH\n')
                    (out/(label+'-visual.txt')).write_text(''.join(f'{u} {u} {u} 20 10 100 1 0 1\n' for u in range(14)))
                group(f'history-{i}')
                for j,v in enumerate(ROUTE,1):
                    if v==i:group(f'visit-{j}')
            cursor=19;rows=[]
            for j,v in enumerate(ROUTE,1):
                rows.append(f'{j} {cursor} {v}\n');cursor=v
                (out/f'visit-{j}-render.txt').write_text(f'RENDERED {j}\n')
            (out/'visits.txt').write_text(''.join(rows));(out/'done').write_text(f'{len(ROUTE)}\n');(out/'receipt.txt').write_text('SCRUB049_MATCH 19\n')
            history,visits=audit(out,snap,steps)
            self.assertEqual(len(history),19);self.assertEqual(len(visits),6)
            (out/'visit-2-round.txt').write_text('9\n')
            with self.assertRaises(ValueError):audit(out,snap,steps)
if __name__=='__main__':unittest.main()
