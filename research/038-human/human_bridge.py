"""Atomic single-turn exchange between an isolated VCMI worker and local UI."""
import json
from pathlib import Path
import time
import threading


def atomic(path, value):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(value, ensure_ascii=False, allow_nan=False))
    tmp.replace(path)


def read(path):
    return json.loads(path.read_text())


class Bridge:
    def __init__(self, run):
        self.run = Path(run)
        self.lock = threading.Lock()

    def state(self):
        return read(self.run / 'state.json')

    def submit(self, turn, action):
        with self.lock:
            state = self.state()
            if (state['status'] != 'turn' or type(turn) is not int or
                type(action) is not int or turn != state['turn'] or
                str(action) not in state['scene']['actions']):
                raise ValueError('stale or illegal action')
            target = self.run / f'move-{turn:04d}.json'
            if target.exists():
                raise ValueError('action already submitted')
            atomic(target, {'turn': turn, 'action': action})


def await_action(run, row, scene, recent):
    run = Path(run)
    turn = row['turn']
    target = run / f'move-{turn:04d}.json'
    if target.exists():
        raise ValueError('unexpected preexisting action')
    atomic(run / 'state.json', dict(status='turn', turn=turn, round=row['round'],
           side=row['side'], values=row['values'], scene=scene, recent=recent))
    while not target.exists():
        time.sleep(.15)
    move = read(target)
    a = move['action']
    if (type(a) is not int or move['turn'] != turn or a not in row['legal_ids'] or
        str(a) not in scene['actions']):
        raise ValueError('illegal human action')
    atomic(run / 'state.json', dict(status='ai', turn=turn, action=a))
    return a
