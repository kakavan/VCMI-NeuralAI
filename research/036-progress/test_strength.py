import json
from pathlib import Path
import tempfile
import unittest
from strength import paired_strength,check_receipt,sha


def interval(v):
    a=[x for seq in v.values() for x in seq]
    return sum(a)/len(a),[min(a),max(a)]


class Strength(unittest.TestCase):
    def test_primary(self):
        rows=[dict(candidate=c,team='A',opponent='af',seed=s,side=side,status='COMPLETE',initial_sha256=str(s),enemy_loss=80+(5 if c=='new' else 0),own_loss=40+(30 if c=='new' else 0)) for c in ('old','new') for s in range(16) for side in (0,1)]
        get=lambda:paired_strength(rows,'old',interval)['primary_comparisons'][0]['verdict']
        self.assertEqual(get(),'BETTER')
        rows[-1]['status']='ROUND_LIMIT';self.assertEqual(get(),'INCONCLUSIVE')
        rows[-1]['status']='COMPLETE';rows[-1]['initial_sha256']='bad';self.assertEqual(get(),'INCONCLUSIVE')
        rows[-1]['initial_sha256']='15'
        for r in rows:r['enemy_loss']=80
        self.assertEqual(get(),'WORSE')
        for r in rows:r['own_loss']=40
        self.assertEqual(get(),'INCONCLUSIVE')

    def test_receipt(self):
        with tempfile.TemporaryDirectory() as d:
            c=Path(d);(c/'battle').mkdir();p=c/'battle/result.json';j={'seed':1,'left':'model:x','right':'af'};h={'0':'hash'}
            p.write_text(json.dumps(dict(seed=1,players=['model:x','af'],model_sha256=h,status='COMPLETE',winner=0,loss_pct=[20,100])))
            r=dict(job=j,model_sha256=h,result_sha256=sha(p),lifecycle=dict(returncode=0,timeout=False,leftover_group=False,forced_cleanup=False,group_present_after_cleanup=False))
            q=c/'lifecycle.json';q.write_text(json.dumps(r));self.assertEqual(check_receipt(c,j,h)['winner'],0)
            r['lifecycle']['timeout']=True;q.write_text(json.dumps(r))
            with self.assertRaises(ValueError):check_receipt(c,j,h)
            r['lifecycle']['timeout']=False;q.write_text(json.dumps(r));p.write_text('{}')
            with self.assertRaises(ValueError):check_receipt(c,j,h)

if __name__=='__main__':unittest.main()
