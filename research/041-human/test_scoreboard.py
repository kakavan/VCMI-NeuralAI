#!/usr/bin/env python3
import unittest
from scoreboard import table,markdown,BASE_CELLS,SEEDS,NAMES,key
from night056_stats import cells,VARIANTS,OLD

def battle(a,d,s,own=.5):
    m={str(i):dict(win=int(i==0),own_loss=own,enemy_loss=.9,own_shooter_remaining=.2) for i in (0,1)}
    return dict(attacker=a,defender=d,seed=s,pre_action_rng=f'r{s}',metrics=m)
def grid(c,own=.5):return [battle(a,d,s,own) for a,d in c for s in SEEDS]
class Tests(unittest.TestCase):
    def test_cells(self):
        self.assertEqual(len(BASE_CELLS),12)
        self.assertEqual(len(SEEDS),64)
        self.assertEqual(NAMES,{'H1':'ranged','B':'base'})
    def test_table(self):
        t=table(grid(BASE_CELLS))
        self.assertEqual(len(t),16)
        self.assertTrue(all(r['complete'] for r in t))
        b=next(r for r in t if r['policy']=='B' and r['side']==1 and r['opponent']=='team')
        self.assertEqual((b['wins'],b['vs_h1_own_loss']['mean']),(0,0.0))
        self.assertIn('| H1 | атака | BASE | 64/64 | 50.0 |',markdown(t))
    def test_missing_is_not_imputed(self):
        rows=[z for z in grid(BASE_CELLS) if key(z)!=('ranged','team',SEEDS[3])]
        r=next(r for r in table(rows) if r['policy']=='H1' and r['side']==0 and r['opponent']=='team')
        self.assertEqual((r['complete'],r['battles']),(False,63))
        self.assertNotIn('wins',r)
    def test_variant_only_when_full(self):
        extra=[c for c in cells(('g',)) if c not in BASE_CELLS]
        full=grid(BASE_CELLS)+grid(extra,.4)
        # G also needs its cells shared with H1/B.
        full+=grid([c for c in cells(('g',)) if c in BASE_CELLS])if any(c in BASE_CELLS for c in cells(('g',))) else []
        self.assertIn('G',{r['policy'] for r in table(full)})
        self.assertNotIn('G',{r['policy'] for r in table(full[:-1])})
if __name__=='__main__':unittest.main()
