#!/usr/bin/env python3
"""Linear pairwise correction on top of frozen TACTIC002 (PLAN-STEP1.md). NumPy only, no battles.

  python3 residual.py train --evidence <tactic003-night dir> --out <new dir>

The 48 test roots are dropped on load and never used.
"""
import argparse
import hashlib
import json
from pathlib import Path
import numpy as np

ROLES = ('MOVE', 'ATTACK', 'DEFENSE', 'TEAM')
TEAMS = ('A', 'B')
BASE_SHA = {'A': 'ee051c3daebcdabcc7b540d682144d9f466334999ea1f660eacadd1550c846f1',
            'B': 'd566d42c45f0e55c05ce89814dfb33941abb4bbc1ca1f091c639200728ad6d1e'}
TYPE_AT = 782          # one-hot of action types 0..4 inside the 901 vector
NAMES = ('destination_known', 'nearest_enemy', 'closing_distance', 'near_allies', 'near_ally_value',
         'melee_threat_value', 'shoot_threat_value', 'shooter_free_approaches', 'shooter_cover_gain',
         'shooter_enemy_contact', 'enemy_shooter_blocks', 'target_value', 'cheap_attacker_ratio',
         'potential_followup_allies', 'followup_acts_after_actor', 'actor_acts_twice_before_enemy',
         'friendly_singleton_present', 'wait_tempo', 'move_distance')
TACTICS = len(NAMES)   # the last columns of the 901 vector
ALPHAS = (1, 3, 10, 30, 100, 300, 1000, 3000)
LAMBDA = .5
TAU = 3.0
MEMBERS = 5
FOLDS = 8
SEED = 540001
TARGETED = (1, 2)      # menu positions: 0 recorded, 1-2 targeted, 3 random control


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def load_base(path, sha):
    raw = Path(path).read_bytes()
    require(hashlib.sha256(raw).hexdigest() == sha, 'base weights hash ' + str(path))
    return {r: [np.asarray(v, np.float32) for v in w] for r, w in json.loads(raw)['models'].items()}


def forecasts(x, model):
    def forward(v, w):
        return np.maximum(v @ w[0] + w[1], 0) @ w[2] + w[3]
    p = np.concatenate([forward(x, model[r]) for r in ROLES], axis=1)
    return np.concatenate((p, forward(p, model['COORDINATOR'])), axis=1)


def features(x, z):
    """34 numbers per action from the 901 matrix and the base forecasts."""
    x = np.asarray(x, np.float32)
    require(x.ndim == 2 and x.shape[1] == 901 and len(z) == len(x), 'feature shape')
    return np.concatenate((x[:, -TACTICS:], x[:, TYPE_AT:TYPE_AT + 5], z), axis=1).astype(np.float64)


def greedy005(z, ids):
    best = float(z[:, 8].max())
    return min((i for i in range(len(ids)) if best - float(z[i, 8]) <= .005),
               key=lambda i: (float(z[i, 9]), ids[i]))


def load_train(evidence):
    e = Path(evidence)
    positions = [p for p in json.loads((e / 'original/positions.json').read_text()) if p['split'] == 'train']
    keep = {p['id'] for p in positions}
    outcomes = {b['id']: b for b in json.loads((e / 'original/outcomes.json').read_text()) if b['id'] in keep}
    base = {t: load_base(e / f'original/reference/{t}/weights.json', BASE_SHA[t]) for t in TEAMS}
    roots = []
    for p in positions:
        x = np.asarray(p['x'], np.float32)
        z = forecasts(x, base[p['team']])
        for i, a in enumerate(p['menu']):
            require(x[i, TYPE_AT + p['action_types'][str(a)]] == 1, 'type column')
            stored = p['actions'][str(a)]['features']
            require(abs(stored['pred_enemy_loss'] - z[i, 8]) < 1e-4, 'forecast parity with the run')
            # the run stored these rounded, so compare at that precision
            require(all(abs(stored[n] - x[i, k - TACTICS]) < 6e-4 for k, n in enumerate(NAMES)), 'tactics columns')
        enemy, own = [], []
        for a in p['menu']:
            rows = [r for r in outcomes[p['id']]['rows'] if r['action'] == a]
            require(len(rows) == 8 and all(r['status'] == 'COMPLETE' for r in rows), 'paired coverage')
            enemy.append(np.mean([r['loss'][1] for r in rows]))
            own.append(np.mean([r['loss'][0] for r in rows]))
        roots.append(dict(id=p['id'], team=p['team'], seed=p['seed'], menu=p['menu'], phi=features(x, z),
                          enemy=np.array(enemy), own=np.array(own), u=np.array(enemy) - LAMBDA * np.array(own),
                          eligible=greedy005(z, p['menu']) == p['menu'].index(p['baseline']) == 0,
                          z=z))
    return roots


def pairs(roots):
    d, t = [], []
    for r in roots:
        for i in range(4):
            for j in range(i + 1, 4):
                d.append(r['phi'][i] - r['phi'][j])
                t.append(r['u'][i] - r['u'][j])
    return np.array(d), np.array(t)


def ridge(roots, alpha):
    """Weights in raw feature units; columns that never differ within a root get zero."""
    d, t = pairs(roots)
    scale = np.sqrt(np.mean(d * d, axis=0))
    live = scale > 1e-8
    s = np.where(live, scale, 1.)
    q = d / s
    theta = np.linalg.solve(q.T @ q + alpha * np.eye(q.shape[1]), q.T @ t)
    return np.where(live, theta / s, 0.)


def fold_of(roots):
    seeds = sorted({r['seed'] for r in roots})
    return {s: i % FOLDS for i, s in enumerate(seeds)}


def pick_alpha(roots, fold):
    """Held-out pair MSE over the folds present in `roots`."""
    keys = sorted({fold[r['seed']] for r in roots})
    score = {}
    for a in ALPHAS:
        err = n = 0
        for k in keys:
            theta = ridge([r for r in roots if fold[r['seed']] != k], a)
            d, t = pairs([r for r in roots if fold[r['seed']] == k])
            err += float(((d @ theta - t) ** 2).sum())
            n += len(t)
        score[a] = err / n
    return min(score, key=lambda a: (score[a], -a))


def ensemble(roots, alpha, seed):
    rng = np.random.default_rng(seed)
    seeds = sorted({r['seed'] for r in roots})
    by = {s: [r for r in roots if r['seed'] == s] for s in seeds}
    return np.array([ridge([r for s in rng.choice(seeds, len(seeds)) for r in by[int(s)]], alpha)
                     for _ in range(MEMBERS)])


def choose(thetas, phi, base, candidates, guard=False, tau=TAU):
    """Index of the action to play. `base` unless every member prefers a candidate by more than tau."""
    if guard:
        return base
    best, value = base, tau
    for c in candidates:
        if c == base:
            continue
        worst = float((thetas @ (phi[c] - phi[base])).min())
        if worst > value:
            best, value = c, worst
    return best


def cluster_ci(values, seeds, draws=20000):
    by = {}
    for v, s in zip(values, seeds):
        by.setdefault(s, []).append(v)
    total = np.array([sum(by[s]) for s in sorted(by)])
    count = np.array([len(by[s]) for s in sorted(by)])
    i = np.random.default_rng(1).integers(0, len(total), (draws, len(total)))
    q = np.quantile(total[i].sum(1) / count[i].sum(1), [.025, .975])
    return [round(float(v), 3) for v in q]


def evaluate(roots, fold, fit_roots=None):
    """Nested CV. `fit_roots` overrides the training pool (shared model)."""
    pool = fit_roots or roots
    rows, err, zero, ok, ok_base, n = [], 0., 0., 0, 0, 0
    alphas = []
    for k in range(FOLDS):
        train = [r for r in pool if fold[r['seed']] != k]
        held = [r for r in roots if fold[r['seed']] == k]
        if not held:
            continue
        alpha = pick_alpha(train, fold)
        alphas.append(alpha)
        theta = ridge(train, alpha)
        thetas = ensemble(train, alpha, SEED + k)
        for r in held:
            d, t = pairs([r])
            pred = d @ theta
            err += float(((pred - t) ** 2).sum())
            zero += float((t ** 2).sum())
            base_d = np.array([r['z'][i, 8] - r['z'][j, 8] for i in range(4) for j in range(i + 1, 4)])
            m = np.abs(t) > 1
            ok += int((np.sign(pred[m]) == np.sign(t[m])).sum())
            ok_base += int((np.sign(base_d[m]) == np.sign(t[m])).sum())
            n += int(m.sum())
            if r['eligible']:
                c = choose(thetas, r['phi'], 0, TARGETED)
                rows.append(dict(id=r['id'], seed=r['seed'], changed=c != 0, du=float(r['u'][c] - r['u'][0]),
                                 enemy=float(r['enemy'][c] - r['enemy'][0]), own=float(r['own'][c] - r['own'][0])))
    changed = [x for x in rows if x['changed']]
    seeds = [x['seed'] for x in rows]
    out = dict(roots=len(roots), eligible=len(rows), overrides=len(changed), alphas=alphas,
               mse_vs_zero=round(1 - err / zero, 4), pair_accuracy=round(ok / n, 4),
               base_pair_accuracy=round(ok_base / n, 4), pairs_scored=n)
    for key in ('du', 'enemy', 'own'):
        v = [x[key] for x in rows]
        out[key] = dict(mean=round(float(np.mean(v)), 3), ci95=cluster_ci(v, seeds))
    out['override_du_up_down'] = [sum(x['du'] > 0 for x in changed), sum(x['du'] < 0 for x in changed)]
    out['gate_pass'] = out['du']['mean'] > 0 and out['overrides'] >= 10
    return out


def train(evidence, out):
    roots = load_train(evidence)
    fold = fold_of(roots)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    report = dict(train_roots=len(roots), test_roots_used=0, lambda_=LAMBDA, tau=TAU, teams={}, shared={})
    for i, t in enumerate(TEAMS):
        mine = [r for r in roots if r['team'] == t]
        report['teams'][t] = evaluate(mine, fold)
        report['shared'][t] = evaluate(mine, fold, fit_roots=roots)
        alpha = pick_alpha(mine, fold)
        thetas = ensemble(mine, alpha, SEED + 100 + i)
        model = dict(schema='castle-residual054-v1', team=t, base_sha256=BASE_SHA[t], alpha=alpha, tau=TAU,
                     lambda_=LAMBDA, gate_pass=report['teams'][t]['gate_pass'], thetas=thetas.tolist())
        (out / f'residual-{t}.json').write_text(json.dumps(model, allow_nan=False) + '\n')
    (out / 'report.json').write_text(json.dumps(report, indent=1, allow_nan=False) + '\n')
    print(json.dumps(report, indent=1))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('command', choices=['train'])
    p.add_argument('--evidence', type=Path, required=True)
    p.add_argument('--out', type=Path, required=True)
    a = p.parse_args()
    train(a.evidence, a.out)


if __name__ == '__main__':
    main()
