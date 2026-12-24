"""Run sandboxed VCMI battles in parallel, with the same guards as the exam."""
import os
import queue
import resource
import shutil
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import common as C
from common import W, require

GIB = 1024 ** 3


class Engine:
    """Holds both self-play locks for its lifetime, so it never runs beside self-play."""

    def __init__(self, root, out, workers):
        require(1 <= workers <= 8, 'workers')
        import exam
        self.root = Path(root).resolve()
        self.out = Path(out)
        self.workers = workers
        state = W.state_dir(self.root)
        lab = self.root / 'programs/vcmi-gym026'
        self.locks = [exam.exclusive(state / 'night.lock'), exam.exclusive(lab / '026C.lock')]
        import castle_pilot011 as P
        from castle_common import scenario, make_map, KNOWLEDGE
        from lesson_maps029 import BASE_SHA, private_map_dir, digest
        self.P, self.F, self.L = P, P.F, P.L
        self.scenario, self.make_map, self.private_map_dir = scenario, make_map, private_map_dir
        self.gym = lab / 'src'
        vc = self.gym / 'vcmi'
        self.binpath = vc / 'rel/bin'
        self.data = (self.binpath / 'data').resolve()
        self.python = lab / 'venv313/bin/python'
        require(self.data == vc / 'data', 'data path')
        for path, ref in ((self.gym, '9cdfe841ba9aa6f72a9508ec0c2eafff97efd99b'), (vc, KNOWLEDGE['source_commit'])):
            require(subprocess.check_output(['git', '-C', str(path), 'rev-parse', 'HEAD'], text=True).strip() == ref,
                    'source pin')
        # A reseed-capable build has another hash: name it explicitly, check_reseed.py then records it.
        pin = os.environ.get('QWEN050_LIBMLCLIENT_SHA', '9cfc966e21b7e8dff29b4258f2fc178bb28dd8b278575cbdaa170fc30dceba93')
        require(digest(self.binpath / 'libmlclient.so') == pin, 'engine pin')
        self.source = self.gym / 'maps/gym/ml-mini.vmap'
        require(digest(self.source) == BASE_SHA, 'base map')
        self.bwrap = shutil.which('bwrap')
        require(self.bwrap is not None, 'bubblewrap missing')

    def binaries(self):
        return {str(p.relative_to(self.binpath)): C.T.digest(p)
                for p in sorted(self.binpath.rglob('*.so*')) if p.is_file() and 'data' not in p.parts[-3:-1]}

    def run(self, jobs):
        """jobs: {id, script, args, env}. Finished jobs (lifecycle.json) are not repeated."""
        battles = self.out / 'battles'
        battles.mkdir(parents=True, exist_ok=True)
        done = lambda j: (battles / j['id'] / 'lifecycle.json').is_file()
        todo = [j for j in jobs if not done(j)]
        print('ENGINE', len(jobs), 'battles,', len(todo), 'to play', flush=True)
        for job in jobs:
            if done(job):
                require(C.load(battles / job['id'] / 'lifecycle.json')['job'] == C.digest_json(job),
                        'finished battle belongs to another job: ' + job['id'])
        if not todo:
            return {}
        F, L = self.F, self.L
        original = F.inventory(self.data)
        size = sum(x.get('size', 0) for x in original.values())
        require(shutil.disk_usage(self.out).free > 100 * GIB + self.workers * size, 'disk reserve')
        slots = self.out / 'slots'
        if slots.exists():
            shutil.rmtree(slots)
        slots.mkdir()
        sc = self.scenario()
        self.make_map(self.source, slots / 'castle.vmap', sc)
        free = queue.Queue()
        for i in range(self.workers):
            slot = slots / f'slot-{i}'
            subprocess.run(['cp', '-a', '--reflink=auto', str(self.data), str(slot)], check=True)
            shutil.copy2(slots / 'castle.vmap', self.private_map_dir(slot) / 'ml-mini.vmap')
            free.put(slot)
        started = time.monotonic()
        usage = resource.getrusage(resource.RUSAGE_CHILDREN)
        failed = []
        finished = [len(jobs) - len(todo)]  # counted, not rescanned: runs have thousands of jobs
        counting = threading.Lock()

        def play(job):
            slot = free.get()
            try:
                case = battles / job['id']
                if case.exists():
                    shutil.rmtree(case)
                case.mkdir()
                env = F.env_for(case, self.binpath, self.gym)
                env['PYTHONPATH'] = str(self.P.AUDIT) + ':' + env.get('PYTHONPATH', '')
                for name in ('CASTLE_RESEED', 'CASTLE_RESEED_TURN'):
                    env.pop(name, None)  # only the job decides, never the caller's shell
                env.update(job.get('env', {}))
                cmd = F.command(self.bwrap, self.data, slot, case,
                                [str(self.python), '-u', job['script'], '--out', str(case / 'battle'), *job['args']])
                t = time.monotonic()
                st = L.invoke(cmd, env, case / 'process.log', timeout=360)
                unclean = any(st[k] for k in ('timeout', 'leftover_group', 'forced_cleanup',
                                              'group_present_after_cleanup'))
                code = st['returncode']
                # castle_dual011 exits 42 at the round limit and writes round-limit.json.
                limited = code == 42 and (case / 'battle/round-limit.json').is_file()
                if unclean or not (limited or (code == 0 and (case / 'battle/result.json').is_file())):
                    failed.append(job['id'])
                    print('ENGINE_FAILED', job['id'], case / 'process.log', flush=True)
                    return
                C.dump(case / 'lifecycle.json', {'job': C.digest_json(job), 'round_limit': limited,
                                                 'seconds': time.monotonic() - t})
                with counting:
                    finished[0] += 1
                    print('ENGINE_BATTLE', job['id'], finished[0], '/', len(jobs),
                          'min', round((time.monotonic() - started) / 60, 1), flush=True)
            finally:
                free.put(slot)

        with ThreadPoolExecutor(max_workers=self.workers) as pool:
            list(pool.map(play, todo))
        require(F.inventory(self.data) == original, 'original game data changed')
        shutil.rmtree(slots)
        after = resource.getrusage(resource.RUSAGE_CHILDREN)
        require(not failed, f'{len(failed)} battles failed; run the same command again to retry them')
        return {'battles': len(todo), 'wall_seconds': time.monotonic() - started,
                'cpu_seconds': after.ru_utime + after.ru_stime - usage.ru_utime - usage.ru_stime}
