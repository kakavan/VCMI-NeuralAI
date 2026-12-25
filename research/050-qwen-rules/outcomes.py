"""Several continuations per action: seed blocks, paired statistics, round-limit handling.

A continuation is the same recorded prefix with the engine RNG reseeded once, at the root
decision, before the action is resolved. All actions of a position share the same seeds, so
differences are paired. `select` seeds are for choosing and for forming rules; `eval` seeds are
only for judging what was already chosen.
"""
import math

import numpy as np

import common as C

BLOCKS = {'select': 510001, 'eval': 520001}  # first reseed value of each block; they never overlap
MIN_SHARE = .75  # a position needs this share of seeds on which EVERY action finished
T95 = (12.71, 4.30, 3.18, 2.78, 2.57, 2.45, 2.36, 2.31, 2.26, 2.23, 2.20, 2.18, 2.16, 2.14, 2.13)
EPS = 1e-9


def seeds(block, count):
    C.require(1 <= count <= 64, 'seeds per block')
    return [BLOCKS[block] + i for i in range(count)]


def valid(entry, block):
    """Seed indices on which all actions finished: identical conditions for every action."""
    runs = [a[block] for a in entry['actions'].values()]
    return [i for i in range(len(entry['seeds'][block])) if all(r[i] is not None for r in runs)]


def complete(entry, block):
    return len(valid(entry, block)) >= max(1, math.ceil(MIN_SHARE * len(entry['seeds'][block])))


def mean(entry, block, action):
    """(enemy_loss, own_loss) over the common seeds."""
    runs = entry['actions'][str(action)][block]
    keep = valid(entry, block)
    return (float(np.mean([runs[i]['enemy'] for i in keep])), float(np.mean([runs[i]['own'] for i in keep])))


def paired(entry, block, action, baseline):
    """Action minus baseline, seed by seed. Enemy loss is primary; own loss decides only when the
    enemy loss is equal on every seed."""
    a, b = entry['actions'][str(action)][block], entry['actions'][str(baseline)][block]
    keep = valid(entry, block)
    enemy = np.array([a[i]['enemy'] - b[i]['enemy'] for i in keep])
    own = np.array([a[i]['own'] - b[i]['own'] for i in keep])
    primary = -own if np.all(np.abs(enemy) <= EPS) else enemy
    n = len(keep)
    centre = float(primary.mean())
    verdict = 'unclear'
    if n >= 3:
        half = (T95[n - 2] if n - 2 < len(T95) else 1.96) * float(primary.std(ddof=1)) / math.sqrt(n)
        verdict = 'positive' if centre - half > EPS else 'negative' if centre + half < -EPS else 'unclear'
    won = lambda runs: float(np.mean([runs[i]['win'] for i in keep]))  # the engine's winner
    return {'seeds': n, 'gain': float(enemy.mean()), 'own_change': float(own.mean()),
            'sd': float(enemy.std(ddof=1)) if n > 1 else 0.,
            'better_share': float(np.mean(primary > EPS)), 'worse_share': float(np.mean(primary < -EPS)),
            'win_change': won(a) - won(b), 'verdict': verdict}


def best(entry, block, actions, baseline):
    """Highest mean on this block; the baseline stays unless something is strictly better."""
    chosen = baseline
    for a in actions:
        if C.better(mean(entry, block, a), mean(entry, block, chosen)):
            chosen = a
    return chosen
