#!/usr/bin/env python3
"""Read-only access to the SELFPLAY008 state and warm-start training (item 2)."""
import argparse
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
RESEARCH = HERE.parent
for _p in ('035-castle', '033-learning', '026-gym-audit'):
    sys.path.insert(0, str(RESEARCH / _p))

import castle_team007 as T  # noqa: E402

TEAMS = ('A', 'B')
# Predeclared before any exam result; change only for a separate, named run.
WARM_EPOCHS = 6
WARM_LR = 4e-4
# Weights the first published SELFPLAY008 cycle (seed 390001) started from: generation 6.
FROZEN_G0006 = {'A': 'c1f4d89c1d5be943da0ac3d30a3e2cc363dc44de6b35bf0213083db4127d3405',
                'B': '2d5dc728ea477f2c31754febc782ec80068a055118f2249d167bc7e4f31095eb'}


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def state_dir(root):
    return Path(root).resolve() / 'data/factions/castle/selfplay008'


def out_dir(root):
    return Path(root).resolve() / 'data/factions/castle/progress036'


def latest(state):
    import json
    m = json.loads((state / 'latest.json').read_text())
    require(set(m['teams']) == set(TEAMS), 'latest.json teams')
    for t, v in m['teams'].items():
        for k in ('model', 'corpus'):
            require(T.digest(state / v[k]) == v[k + '_sha256'], f'{t} {k} hash (is self-play writing now?)')
    return m


def corpus(state, meta, team):
    with np.load(state / meta['teams'][team]['corpus'], allow_pickle=False) as z:
        return z['x'], z['y'], z['groups']


def find_by_sha(state, sha):
    hits = sorted(p for p in state.rglob('weights.json') if T.digest(p) == sha)
    require(hits, 'no weights.json with sha256 ' + sha)
    return hits[0]


def generation_weights(state, number, team):
    """weights.json of generation N. Session directories hold <session>/GNNNN/<team>/."""
    meta = latest(state)
    if number == meta['generation']:
        return state / meta['teams'][team]['model']
    hits = sorted(state.glob(f'*/G{number:04d}/{team}/weights.json'))
    if number == 6 and not hits:
        return find_by_sha(state, FROZEN_G0006[team])
    require(hits, f'generation {number} of team {team} not found')
    require(len({T.digest(p) for p in hits}) == 1, f'generation {number} of team {team} is ambiguous')
    return hits[0]


def fit_from(x, y, seed, init=None, epochs=24, lr=.002):
    """castle_team007.fit with optional starting weights and step size.

    With init=None, epochs=24, lr=.002 it is bit-identical to fit (see test).
    Adam moments start at zero in both cases: the checkpoints do not store them.
    """
    rng = np.random.default_rng(seed)
    dim = x.shape[1]
    hidden = 32
    w = [rng.normal(0, (2 / dim) ** .5, (dim, hidden)).astype(np.float32), np.zeros(hidden, np.float32),
         rng.normal(0, .1, (hidden, 2)).astype(np.float32), np.zeros(2, np.float32)]
    if init is not None:
        require([a.shape for a in init] == [a.shape for a in w], 'initial weight shape')
        w = [np.array(a, dtype=np.float32, copy=True) for a in init]
    m = [np.zeros_like(v) for v in w]
    v = [np.zeros_like(z) for z in w]
    t = 0
    for _ in range(epochs):
        for idx in np.array_split(rng.permutation(len(x)), max(1, (len(x) + 127) // 128)):
            z = x[idx]
            h = np.maximum(z @ w[0] + w[1], 0)
            d = 2 * (h @ w[2] + w[3] - y[idx]) / len(idx)
            dh = (d @ w[2].T) * (h > 0)
            grads = [z.T @ dh, dh.sum(0), h.T @ d, d.sum(0)]
            t += 1
            for i, g in enumerate(grads):
                g = np.clip(g, -5, 5)
                m[i] = .9 * m[i] + .1 * g
                v[i] = .999 * v[i] + .001 * g * g
                w[i] -= lr * (m[i] / (1 - .9 ** t)) / (np.sqrt(v[i] / (1 - .999 ** t)) + 1e-8)
    require(all(np.isfinite(a).all() for a in w), 'weights finite')
    return w


def train_from(x, y, groups, seed, init=None, epochs=24, lr=.002):
    """Same data split and per-role seeds as castle_team007.train."""
    coord = np.array([int(g[:8], 16) % 4 == 0 for g in groups])
    require(coord.sum() >= 12 and (~coord).sum() >= 24, 'insufficient disjoint training groups')
    start = (lambda r: None) if init is None else (lambda r: init[r])
    with ThreadPoolExecutor(max_workers=4) as pool:
        models = dict(zip(T.ROLES, pool.map(
            lambda i: fit_from(x[~coord], y[~coord, 2 * i:2 * i + 2], seed + i, start(T.ROLES[i]), epochs, lr),
            range(4))))
    p = np.concatenate([T.forward(x[coord], models[r]) for r in T.ROLES], axis=1)
    models['COORDINATOR'] = fit_from(p, y[coord, 8:], seed + 4, start('COORDINATOR'), epochs, lr)
    return models


def main():
    """Warm candidate: previous generation's weights, fine-tuned on the latest corpus."""
    p = argparse.ArgumentParser(description=main.__doc__)
    p.add_argument('--root', type=Path, required=True)
    p.add_argument('--name', default='warm')
    p.add_argument('--epochs', type=int, default=WARM_EPOCHS)
    p.add_argument('--lr', type=float, default=WARM_LR)
    a = p.parse_args()
    require(a.epochs > 0 and 0 < a.lr <= .002, 'epochs/lr')
    state = state_dir(a.root)
    meta = latest(state)
    n = meta['generation']
    out = out_dir(a.root) / 'candidates' / f'{a.name}-G{n:04d}'
    out.mkdir(parents=True)
    info = {'from_generation': n - 1, 'corpus_generation': n, 'epochs': a.epochs, 'lr': a.lr, 'teams': {}}
    for i, team in enumerate(TEAMS):
        x, y, g = corpus(state, meta, team)
        prev = generation_weights(state, n - 1, team)
        models = train_from(x, y, g, 60050 + 10 * n + 100000 * i, T.load(prev), a.epochs, a.lr)
        (out / team).mkdir()
        T.save(out / team / 'weights.json', models)
        info['teams'][team] = {'examples': len(x), 'previous_sha256': T.digest(prev),
                               'corpus_sha256': meta['teams'][team]['corpus_sha256'],
                               'model_sha256': T.digest(out / team / 'weights.json')}
        print('WARM_TRAINED', team, len(x), 'examples', flush=True)
    import json
    (out / 'candidate.json').write_text(json.dumps(info, indent=2) + '\n')
    print('CANDIDATE', out)


if __name__ == '__main__':
    main()
