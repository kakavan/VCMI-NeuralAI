"""Run sandboxed VCMI battles in parallel, with the same guards as the exam.

An experimental Gym build lives in its own lab folder (src/, src/vcmi/rel/bin, optionally venv313/)
with qwen050-build.json: {"libmlclient_sha256", "gym_commit", "vcmi_commit"}. Inside the sandbox the
working build's sources are then hidden, so nothing can be loaded from it by accident.
"""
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
GYM_COMMIT = '9cdfe841ba9aa6f72a9508ec0c2eafff97efd99b'
LIBMLCLIENT = '9cfc966e21b7e8dff29b4258f2fc178bb28dd8b278575cbdaa170fc30dceba93'


def git(path, *args):
    return subprocess.check_output(['git', '-C', str(path), *args], text=True).strip()


def build_pins(working, lab, vcmi_commit):
    """(gym commit, vcmi commit, libmlclient sha) this lab must have."""
    if lab == working:
        return GYM_COMMIT, vcmi_commit, LIBMLCLIENT
    require(working not in lab.parents and lab not in working.parents, 'experimental lab overlaps the working one')
    manifest = lab / 'qwen050-build.json'
    require(manifest.is_file(), 'experimental lab needs qwen050-build.json')
    m = C.load(manifest)
    for path, upstream, commit in ((lab / 'src', GYM_COMMIT, m['gym_commit']),
                                   (lab / 'src/vcmi', vcmi_commit, m['vcmi_commit'])):
        require(subprocess.run(['git', '-C', str(path), 'merge-base', '--is-ancestor', upstream, commit]).returncode == 0,
                'experimental build is not based on the pinned upstream')
    return m['gym_commit'], m['vcmi_commit'], m['libmlclient_sha256']


def libraries(lab):
    """Native libraries of the build; none may be a link to outside its own lab."""
    found = {}
    for pattern in ('src/vcmi/rel/bin/**/*.so*', 'src/vcmi_gym/**/*.so*'):
        for p in sorted(lab.glob(pattern)):
            if p.is_file():
                require(lab in p.resolve().parents, 'library links outside the lab: ' + str(p))
                found[str(p.relative_to(lab))] = p
    return found


class Engine:
    """Holds both self-play locks for its lifetime, so it never runs beside self-play."""

    def __init__(self, root, out, workers, gym_lab=None):
        require(1 <= workers <= 8, 'workers')
        import exam
        self.root = Path(root).resolve()
        self.out = Path(out)
        self.workers = workers
        state = W.state_dir(self.root)
        working = (self.root / 'programs/vcmi-gym026').resolve()
        self.lab = lab = Path(gym_lab).resolve() if gym_lab else working
        self.experimental = lab != working
        self.hidden = working / 'src' if self.experimental else None
        # The working locks are taken in both cases: no experiment beside self-play.
        self.locks = [exam.exclusive(state / 'night.lock'), exam.exclusive(working / '026C.lock')]
        import castle_pilot011 as P
        from castle_common import scenario, make_map, KNOWLEDGE
        from lesson_maps029 import BASE_SHA, private_map_dir, digest
        self.P, self.F, self.L = P, P.F, P.L
        self.scenario, self.make_map, self.private_map_dir = scenario, make_map, private_map_dir
        self.gym = lab / 'src'
        vc = self.gym / 'vcmi'
        self.binpath = vc / 'rel/bin'
        self.data = (self.binpath / 'data').resolve()
        self.python = (lab if (lab / 'venv313').is_dir() else working) / 'venv313/bin/python'
        require(self.data == vc / 'data', 'data path')
        gym_commit, vcmi_commit, library = build_pins(working, lab, KNOWLEDGE['source_commit'])
        for path, ref in ((self.gym, gym_commit), (vc, vcmi_commit)):
            require(git(path, 'rev-parse', 'HEAD') == ref, 'source pin')
        require(digest(self.binpath / 'libmlclient.so') == library, 'engine pin')
        self.source = self.gym / 'maps/gym/ml-mini.vmap'
        require(digest(self.source) == BASE_SHA, 'base map')
        self.bwrap = shutil.which('bwrap')
        require(self.bwrap is not None, 'bubblewrap missing')

    def identity(self):
        """What the reseed check approves: the lab, its sources including local patches, its libraries."""
        sources = {name: C.digest_json([git(path, 'rev-parse', 'HEAD'), git(path, 'diff', 'HEAD')])
                   for name, path in (('gym', self.gym), ('vcmi', self.gym / 'vcmi'))}
        return {'lab': str(self.lab), 'sources': sources,
                'libraries': {name: C.T.digest(p) for name, p in libraries(self.lab).items()}}

    def command(self, slot, case, args):
        cmd = self.F.command(self.bwrap, self.data, slot, case, args)
        if self.hidden:
            split = cmd.index('--')
            cmd[split:split] = ['--tmpfs', str(self.hidden)]
        return cmd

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
                cmd = self.command(slot, case, [str(self.python), '-u', job['script'], '--out', str(case / 'battle'),
                                                *job['args']])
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
