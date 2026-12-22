"""One battle per process: connect to the first real observation, no initial reset."""
from threading import Event, Lock


def initial_observation(env):
    return env.filter_obs(env.connector.connect_as(env.role))


class TerminalHandoff:
    def __init__(self):
        self.lock = Lock()
        self.ends = {}
        self.done = Event()

    def record(self, side, end, persist):
        with self.lock:
            if side not in (0, 1) or side in self.ends or not end["terminal"] or end["truncated"]:
                raise ValueError("invalid terminal handoff")
            persist()
            self.ends[side] = end
            first = len(self.ends) == 1
            if not first:
                self.done.set()
            return first
