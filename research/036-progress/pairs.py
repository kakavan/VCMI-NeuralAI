#!/usr/bin/env python3
"""Warm start against training from scratch, on the same corpus, for several source generations.

build:   candidates cold<N> (random init) and warm<N> (weights N-1), both trained on corpus N.
analyze: paired warm - cold per generation from an exam report.
"""
import argparse
import json
from pathlib import Path
import numpy as np

import warmfit as W
from warmfit import T, require


def corpus_of(state, number, team):
    hits = sorted(state.glob(f'*/G{number:04d}/{team}/experience.npz'))
    require(hits and len({T.digest(p) for p in hits}) == 1, f'corpus of G{number:04d}/{team} not found or ambiguous')
    with np.load(hits[0], allow_pickle=False) as z:
        return (z['x'], z['y'], z['groups']), T.digest(hits[0])


def build(root, generations):
    state = W.state_dir(root)
    base = W.out_dir(root) / 'pairs'
    args = []
    for n in generations:
        dirs = {k: base / f'{k}{n}' for k in ('cold', 'warm')}
        if not all((d / 'candidate.json').exists() for d in dirs.values()):
            info = {k: {'corpus_generation': n, 'teams': {}} for k in dirs}
            for i, team in enumerate(W.TEAMS):
                (x, y, g), sha = corpus_of(state, n, team)
                seed = 60050 + 10 * n + 100000 * i  # the live self-play seed
                previous = T.load(W.generation_weights(state, n - 1, team))
                models = {'cold': T.train(x, y, g, seed)[0],
                          'warm': W.train_from(x, y, g, seed, previous, W.WARM_EPOCHS, W.WARM_LR)}
                for kind, m in models.items():
                    (dirs[kind] / team).mkdir(parents=True, exist_ok=True)
                    path = dirs[kind] / team / 'weights.json'
                    if path.exists():
                        path.unlink()
                    T.save(path, m)
                    info[kind]['teams'][team] = {'corpus_sha256': sha, 'model_sha256': T.digest(path)}
                print('PAIR_TRAINED', n, team, flush=True)
            for kind, d in dirs.items():
                (d / 'candidate.json').write_text(json.dumps(info[kind], indent=2) + '\n')
        args += [f'--candidate {kind}{n}=dir:{d}' for kind, d in dirs.items()]
    print('EXAM_ARGS', ' '.join(args))
    return args


def analyze(report, interval):
    rows = report['battles']
    index = {(r['candidate'], r['team'], r['opponent'], r['seed'], r['side']): r for r in rows}
    numbers = sorted(int(c[4:]) for c in {r['candidate'] for r in rows} if c.startswith('warm') and c[4:].isdigit())
    result = []
    for team in W.TEAMS:
        pooled = {}
        for n in numbers:
            diffs, capped = {}, 0
            for r in rows:
                if r['candidate'] != f'warm{n}' or r['team'] != team:
                    continue
                cold = index[f'cold{n}', team, r['opponent'], r['seed'], r['side']]
                if r['status'] != 'COMPLETE' or cold['status'] != 'COMPLETE':
                    capped += 1
                    continue
                d = r['enemy_loss'] - cold['enemy_loss']
                diffs.setdefault(r['seed'], []).append(d)
                pooled.setdefault(r['seed'], []).append(d)
            mean, ci = interval(diffs)
            result.append({'team': team, 'generation': n, 'warm_minus_cold_enemy_pp': mean, 'ci95': ci,
                           'capped_pairs': capped})
        mean, ci = interval(pooled)
        positive = sum(x['warm_minus_cold_enemy_pp'] > 0 for x in result if x['team'] == team)
        result.append({'team': team, 'generation': 'pooled', 'warm_minus_cold_enemy_pp': mean, 'ci95': ci,
                       'generations_favouring_warm': f'{positive}/{len(numbers)}'})
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest='command', required=True)
    b = sub.add_parser('build')
    b.add_argument('--root', type=Path, required=True)
    b.add_argument('--generation', type=int, action='append', required=True)
    z = sub.add_parser('analyze')
    z.add_argument('--report', type=Path, required=True)
    a = p.parse_args()
    if a.command == 'build':
        build(a.root, sorted(set(a.generation)))
    else:
        import exam
        for row in analyze(json.loads(a.report.read_text()), exam.interval):
            print(json.dumps(row))


if __name__ == '__main__':
    main()
