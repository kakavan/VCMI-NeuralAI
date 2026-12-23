#!/usr/bin/env python3
"""Item 3: fixed exam. Candidates against opponents that never change. Read-only for self-play."""
import argparse
import gzip
import hashlib
from strength import check_receipt,paired_strength,sha
import fcntl
import json
import queue
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np

import warmfit as W
from warmfit import T, require

HERE = Path(__file__).resolve().parent
# Fixed and never used by self-play (which counts up from 390001 in blocks of 8).
SEEDS = {'exam': 790001, 'holdout': 890001, 'champion040': 990001}
SEED_COUNT = 16
OPPONENTS = ('attack_first', 'retaliation_aware', 'frozen')
GIB = 1024 ** 3


def candidate_weights(state, spec, team):
    """'latest', 'gen:N' or 'dir:PATH' (PATH holds A/weights.json and B/weights.json)."""
    if spec == 'latest':
        return state / W.latest(state)['teams'][team]['model']
    if spec.startswith('gen:'):
        return W.generation_weights(state, int(spec[4:]), team)
    require(spec.startswith('dir:'), 'candidate must be latest, gen:N or dir:PATH: ' + spec)
    path = Path(spec[4:]).resolve() / team / 'weights.json'
    require(path.is_file(), f'missing {path}')
    return path


def schedule(candidates, frozen, seeds, opponents=OPPONENTS):
    """Every candidate/team meets every opponent on every seed from both sides.

    candidates: {name: {team: weights path}}, frozen: {team: weights path}.
    """
    jobs = []
    for name, teams in candidates.items():
        for team, weights in teams.items():
            for opponent in opponents:
                other = 'model:' + str(frozen[team]) if opponent == 'frozen' else opponent
                for seed in seeds:
                    for side in (0, 1):
                        players = ['model:' + str(weights), other]
                        if side:
                            players.reverse()
                        jobs.append({'id': f'{name}-{team}-{opponent}-{seed}-{side}', 'candidate': name,
                                     'team': team, 'opponent': opponent, 'seed': seed, 'side': side,
                                     'left': players[0], 'right': players[1]})
    return jobs


def score(job, result):
    side = job['side']
    return {**{k: job[k] for k in ('candidate', 'team', 'opponent', 'seed', 'side')},
            'status': result['status'], 'win': int(result['winner'] == side),
            'own_loss': float(result['loss_pct'][side]), 'enemy_loss': float(result['loss_pct'][1 - side])}


def interval(by_seed, draws=4000):
    """Bootstrap over seeds: both sides and all opponents of one seed stay together."""
    values = np.asarray([np.mean(v) for _, v in sorted(by_seed.items())])
    rng = np.random.default_rng(36)
    means = values[rng.integers(0, len(values), (draws, len(values)))].mean(1)
    return float(values.mean()), [float(np.quantile(means, .025)), float(np.quantile(means, .975))]


def summarize(rows, reference):
    """Per candidate/team/opponent means, and paired margin differences against `reference`."""
    table = {}
    for r in rows:
        table.setdefault((r['candidate'], r['team'], r['opponent']), []).append(r)
    cells = [{'candidate': c, 'team': t, 'opponent': o, 'battles': len(v),
              'wins': sum(x['win'] for x in v),
              'round_limits': sum(x['status'] == 'ROUND_LIMIT' for x in v),
              'own_loss': float(np.mean([x['own_loss'] for x in v])),
              'enemy_loss': float(np.mean([x['enemy_loss'] for x in v]))}
             for (c, t, o), v in sorted(table.items())]
    index = {(r['candidate'], r['team'], r['opponent'], r['seed'], r['side']): r for r in rows}
    versus = []
    for name in sorted({r['candidate'] for r in rows} - {reference}):
        for team in W.TEAMS:
            margin, wins = {}, {}
            for r in rows:
                if r['candidate'] != name or r['team'] != team:
                    continue
                base = index[reference, team, r['opponent'], r['seed'], r['side']]
                margin.setdefault(r['seed'], []).append(
                    (r['enemy_loss'] - r['own_loss']) - (base['enemy_loss'] - base['own_loss']))
                wins.setdefault(r['seed'], []).append(100 * (r['win'] - base['win']))
            if not margin:
                continue
            mean, ci = interval(margin)
            win_mean, win_ci = interval(wins)
            verdict = 'BETTER' if ci[0] > 0 else 'WORSE' if ci[1] < 0 else 'INCONCLUSIVE'
            versus.append({'candidate': name, 'reference': reference, 'team': team,
                           'margin_diff_pp': mean, 'margin_ci95': ci, 'win_rate_diff_pp': win_mean,
                           'win_rate_ci95': win_ci, 'verdict': verdict})
    return {'cells': cells, 'versus_reference': versus}


def exclusive(path):
    f = path.open('a')
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        raise SystemExit(f'BUSY: {path} is locked. Stop self-play first; the exam never runs beside it.')
    return f


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root', type=Path, required=True)
    p.add_argument('--candidate', action='append', required=True, metavar='NAME=SPEC',
                   help='first one is the reference, e.g. old=gen:19 cold=latest warm=dir:/path')
    p.add_argument('--run', required=True, help='name of this exam; the same name resumes it')
    p.add_argument('--set', choices=tuple(SEEDS), default='exam')
    p.add_argument('--seeds', type=int, default=SEED_COUNT)
    p.add_argument('--workers', type=int, default=8)
    a = p.parse_args()
    require(1 <= a.seeds <= SEED_COUNT and 1 <= a.workers <= 8, 'seeds/workers')
    require(a.run.replace('-', '').replace('_', '').isalnum(), 'run name')
    root = a.root.resolve()
    state = W.state_dir(root)
    lab = root / 'programs/vcmi-gym026'
    # Self-play holds night.lock for the whole session and 026C.lock during battles.
    locks = [exclusive(state / 'night.lock'), exclusive(lab / '026C.lock')]

    import castle_pilot011 as P
    from castle_common import scenario, make_map, KNOWLEDGE, validate_records, validate_initial
    from lesson_maps029 import BASE_SHA, private_map_dir, digest
    F, L = P.F, P.L
    gym = lab / 'src'
    vc = gym / 'vcmi'
    binpath = vc / 'rel/bin'
    data = (binpath / 'data').resolve()
    engine = lab / 'venv313/bin/python'
    require(data == vc / 'data', 'data path')
    for path, ref in ((gym, '9cdfe841ba9aa6f72a9508ec0c2eafff97efd99b'), (vc, KNOWLEDGE['source_commit'])):
        require(subprocess.check_output(['git', '-C', str(path), 'rev-parse', 'HEAD'], text=True).strip() == ref, 'source pin')
    require(digest(binpath / 'libmlclient.so') == '9cfc966e21b7e8dff29b4258f2fc178bb28dd8b278575cbdaa170fc30dceba93', 'engine pin')
    source = gym / 'maps/gym/ml-mini.vmap'
    require(digest(source) == BASE_SHA, 'base map')
    bwrap = shutil.which('bwrap')
    require(bwrap is not None, 'bubblewrap missing')

    candidates, specs = {}, {}
    for item in a.candidate:
        name, _, spec = item.partition('=')
        require(name.replace('_', '').isalnum() and spec and name not in candidates, 'candidate ' + item)
        candidates[name] = {t: candidate_weights(state, spec, t) for t in W.TEAMS}
        specs[name] = spec
    frozen = {t: W.find_by_sha(state, W.FROZEN_G0006[t]) for t in W.TEAMS}

    out = W.out_dir(root) / f'{a.set}-{a.run}'
    out.mkdir(parents=True, exist_ok=True)
    # Candidates are copied, so a resumed exam cannot silently switch weights ("latest" moves).
    shas = {}
    for name, teams in candidates.items():
        for team, path in teams.items():
            copy = out / 'weights' / name / team / 'weights.json'
            copy.parent.mkdir(parents=True, exist_ok=True)
            if not copy.exists():
                shutil.copy2(path, copy)
            require(T.digest(copy)==T.digest(path),'candidate copy hash')
            candidates[name][team] = copy
            shas[f'{name}/{team}'] = T.digest(copy)
    for team,path in frozen.items():
        copy=out/'weights'/'frozen-G0006'/team/'weights.json'
        copy.parent.mkdir(parents=True,exist_ok=True)
        if not copy.exists():shutil.copy2(path,copy)
        require(T.digest(copy)==W.FROZEN_G0006[team],'frozen copy hash')
        frozen[team]=copy
    model_hashes={str(p):shas[f'{name}/{team}'] for name,teams in candidates.items() for team,p in teams.items()}
    model_hashes.update({str(p):W.FROZEN_G0006[t] for t,p in frozen.items()})
    def expected(job):
        return {str(side):model_hashes[spec[6:]] for side,spec in enumerate((job['left'],job['right'])) if spec.startswith('model:')}
    manifest = {'candidates': specs, 'weights_sha256': shas, 'frozen_sha256': W.FROZEN_G0006,
                'seed_set': a.set, 'seeds': [SEEDS[a.set] + i for i in range(a.seeds)],
                'task_commit': subprocess.check_output(['git', '-C', str(HERE), 'rev-parse', 'HEAD'], text=True).strip()}
    mpath = out / 'manifest.json'
    if mpath.exists():
        old = json.loads(mpath.read_text())
        require(old == manifest,
                'this run name belongs to a different exam; choose another --run')
    else:
        mpath.write_text(json.dumps(manifest, indent=2) + '\n')

    jobs = schedule(candidates, frozen, manifest['seeds'])
    battles = out / 'battles'
    battles.mkdir(exist_ok=True)

    def done(job):
        case=battles/job['id']
        return (case/'battle/result.json').is_file() and (case/'lifecycle.json').is_file()

    todo = [j for j in jobs if not done(j)]
    print('EXAM', len(jobs), 'battles,', len(todo), 'to play', flush=True)
    slots_dir = out / 'slots'
    failures = []
    if todo:
        original = F.inventory(data)
        size = sum(x.get('size', 0) for x in original.values())
        require(shutil.disk_usage(out).free > 100 * GIB + a.workers * size, 'disk reserve')
        sc = scenario()
        if slots_dir.exists():
            shutil.rmtree(slots_dir)
        slots_dir.mkdir()
        sc['map_sha256'] = make_map(source, slots_dir / 'castle.vmap', sc)
        free = queue.Queue()
        for i in range(a.workers):
            slot = slots_dir / f'slot-{i}'
            subprocess.run(['cp', '-a', '--reflink=auto', str(data), str(slot)], check=True)
            shutil.copy2(slots_dir / 'castle.vmap', private_map_dir(slot) / 'ml-mini.vmap')
            free.put(slot)
        started = time.monotonic()

        def play(job):
            slot = free.get()
            try:
                case = battles / job['id']
                if case.exists():
                    old=out/'unfinished';old.mkdir(exist_ok=True)
                    case.rename(old/f'{job["id"]}-{time.time_ns()}')
                case.mkdir()
                env = F.env_for(case, binpath, gym)
                env['PYTHONPATH'] = str(P.AUDIT) + ':' + env.get('PYTHONPATH', '')
                cmd = F.command(bwrap, data, slot, case,
                                [str(engine), '-u', str(HERE / 'exam_dual.py'), '--out', str(case / 'battle'),
                                 '--seed', str(job['seed']), '--left', job['left'], '--right', job['right']])
                st = L.invoke(cmd, env, case / 'process.log', timeout=360)
                bad = st['returncode'] != 0 or any(st[k] for k in ('timeout', 'leftover_group', 'forced_cleanup',
                                                                   'group_present_after_cleanup'))
                if bad:
                    result = case / 'battle/result.json'
                    if result.exists():
                        result.rename(case / 'battle/result.rejected.json')
                    failures.append(job['id'])
                    print('EXAM_FAILED', job['id'], case / 'process.log', flush=True)
                else:
                    result=case/'battle/result.json'
                    require(result.is_file(),'missing successful result')
                    F.dump(case/'lifecycle.json',dict(job=job,model_sha256=expected(job),result_sha256=sha(result),
                           journal_sha256=sha(case/'battle/decisions.jsonl'),lifecycle=st))
                    check_receipt(case,job,expected(job))
                    print('EXAM_BATTLE', job['id'], sum(map(done, jobs)), '/', len(jobs),
                          'min', round((time.monotonic() - started) / 60, 1), flush=True)
            finally:
                free.put(slot)

        with ThreadPoolExecutor(max_workers=a.workers) as pool:
            list(pool.map(play, todo))
        require(F.inventory(data) == original, 'original game data changed')
        shutil.rmtree(slots_dir)
    if failures:
        print('EXAM_INCOMPLETE', len(failures), 'failed; run the same command again to retry them.')
        return 1

    require(all(T.digest(Path(p))==h for p,h in model_hashes.items()),'weights changed during exam')
    rows=[]
    for j in jobs:
        case=battles/j['id'];r=check_receipt(case,j,expected(j));bp=case/'battle'
        journal=bp/'decisions.jsonl';receipt=json.loads((case/'lifecycle.json').read_text())
        require(sha(journal)==receipt['journal_sha256'],'journal hash')
        decisions=[json.loads(line) for line in journal.read_text().splitlines()]
        require(decisions and [v['turn'] for v in decisions]==list(range(1,len(decisions)+1)),'journal coverage')
        validate_initial(decisions[0])
        require(all(v['side'] in (0,1) and v['policy']==(j['left'],j['right'])[v['side']] and v['chosen'] in v['legal_ids'] for v in decisions),'journal policy/legality')
        if r['status']=='COMPLETE':
            ends={s:json.loads((bp/f'terminal-{s}.json').read_text()) for s in (0,1)}
            for s in ends:
                with gzip.open(bp/f'terminal-{s}-graph.json.gz','rb') as f:raw=f.read()
                require(hashlib.sha256(raw).hexdigest()==ends[s]['graph_sha256'],'terminal graph hash')
            audited=validate_records(decisions,ends)
            require(all(r[k]==v for k,v in audited.items()),'independent terminal journal validation')
            require(r['final_values'][1-r['winner']]==0,'loser value')
        else:
            with gzip.open(bp/'round-limit-graph.json.gz','rb') as f:raw=f.read()
            require(hashlib.sha256(raw).hexdigest()==r['graph_sha256'] and r['round']>=r['max_rounds'] and len(decisions)==r['decisions'],'round cap evidence')
            require(r['initial_values']==decisions[0]['values'] and r['loss_pct']==[100*(x-y)/x for x,y in zip(r['initial_values'],r['final_values'])],'round cap losses')
        rows.append(dict(score(j,r),initial_sha256=decisions[0]['canonical_sha256'],result_sha256=receipt['result_sha256']))
    reference = next(iter(candidates))
    descriptive=summarize(rows,reference)
    for v in descriptive['versus_reference']:v['margin_verdict_not_primary']=v.pop('verdict')
    report = {**manifest, 'reference': reference, **descriptive, **paired_strength(rows,reference,interval), 'battles': rows}
    (out / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
    for c in report['cells']:
        print(f"{c['candidate']:>8} {c['team']} {c['opponent']:<18} wins {c['wins']:>2}/{c['battles']} "
              f"enemy {c['enemy_loss']:5.1f}% own {c['own_loss']:5.1f}%")
    for v in report['primary_comparisons']:
        print('EXAM_PRIMARY',json.dumps(v,sort_keys=True),flush=True)
    print('REPORT', out / 'report.json')
    del locks
    return 0


if __name__ == '__main__':
    sys.exit(main())
