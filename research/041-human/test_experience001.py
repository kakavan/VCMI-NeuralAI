#!/usr/bin/env python3
import tempfile,unittest
from pathlib import Path
import numpy as np
from experience001_core import choose,empty,fit,predict,database,append_pair,load_pairs,split
class Tests(unittest.TestCase):
    def test_fallback(self):
        self.assertEqual(choose(empty(),{'4':[1,2],'5':[2,3]},5),5)
    def test_learn_and_persist(self):
        rows=[];rng=np.random.default_rng(3)
        for group in range(100):
            for i in range(4):
                x=rng.uniform(-1,1,3);y=rng.uniform(-1,1,3)
                rows.append(dict(id=f'{group}:{i}',group=str(group),incumbent='old',baseline=x.tolist(),alternative=y.tolist(),
                    delta=[.15*(y[0]-x[0]),.25*(y[1]-x[1]),.1*(y[2]-x[2])]))
        m,info=fit(rows,1,'old');self.assertIsNotNone(m,info)
        self.assertLess(info['validation_mse'],info['zero_mse'])
        self.assertEqual(predict(m,[[0.,0.,0.]]).shape,(1,3))
        with tempfile.TemporaryDirectory() as d:
            c=database(Path(d)/'db');c.execute('INSERT INTO generations(run,status) VALUES(?,?)',('run','RUNNING'))
            append_pair(c,1,rows[0]);append_pair(c,1,rows[0]);c.commit()
            self.assertEqual(load_pairs(c),[rows[0]]);c.close()
    def test_insufficient(self):
        self.assertIsNone(fit([],1,'old')[0])
if __name__=='__main__':unittest.main()
