import tempfile
import threading
import time
import unittest
from pathlib import Path
from human_bridge import Bridge, atomic, await_action


class Tests(unittest.TestCase):
    def test_move(self):
        with tempfile.TemporaryDirectory() as d:
            run = Path(d)
            atomic(run / 'state.json', {'status':'boot'})
            b = Bridge(run)
            row = dict(turn=4, round=1, side=0, values=[500,500], legal_ids=[7])
            scene = {'actions':{'7':{'type':0}}}
            answer = []
            th = threading.Thread(target=lambda: answer.append(await_action(run,row,scene,[])), daemon=True)
            th.start()
            for i in range(100):
                if b.state()['status'] == 'turn':
                    break
                time.sleep(.01)
            for t,a in [(3,7),(4,8),(4,True),(True,7)]:
                with self.assertRaises(ValueError):
                    b.submit(t,a)
            b.submit(4,7)
            with self.assertRaises(ValueError):
                b.submit(4,7)
            th.join(2)
            self.assertEqual(answer,[7])
            self.assertEqual(b.state()['status'],'ai')


if __name__ == '__main__':
    unittest.main()
