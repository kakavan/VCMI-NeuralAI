"""Independent team experience and balanced-side results."""
import numpy as np

TEAMS = ('A', 'B')
BOOT = 396
CAP = 20000


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def append_experience(old, x, y, groups, owners, team, bootstrap=BOOT, cap=CAP):
    a, b, g = old
    require(team in TEAMS and len(x) == len(y) == len(groups) == len(owners), 'experience schema')
    require(set(owners.tolist()) == set(TEAMS), 'both teams need experience')
    require(x.ndim == a.ndim == 2 and x.shape[1] == a.shape[1] and y.shape == (len(x), 10), 'experience dimensions')
    require(len(a) == len(b) == len(g) and len(a) >= bootstrap and cap > bootstrap, 'corpus dimensions')
    require(np.isfinite(x).all() and np.isfinite(y).all(), 'experience finite')
    mask = owners == team
    parts = tuple(np.concatenate((old_part, new[mask])) for old_part, new in zip(old, (x, y, groups)))
    if len(parts[0]) > cap:
        keep = np.r_[np.arange(bootstrap), np.arange(len(parts[0]) - (cap-bootstrap), len(parts[0]))]
        parts = tuple(v[keep] for v in parts)
    return parts


def batch_score(report):
    summary = {t: {'wins': 0, 'battles': 0, 'as_attacker': 0, 'own_loss_sum_pp': 0., 'enemy_loss_sum_pp': 0.} for t in TEAMS}
    baseline = [r for r in report['rows'] if r['case'] == f"{r['seed']}-baseline"]
    require(4<=len(baseline)<=8 and len({r['seed'] for r in baseline})==len(baseline), 'baseline coverage')
    for r in baseline:
        pair = [r['left'], r['right']]
        require(set(pair) == set(TEAMS) and r['winner'] in (0, 1), 'team result')
        for side, team in enumerate(pair):
            v = summary[team]
            v['battles'] += 1
            v['wins'] += int(r['winner'] == side)
            v['as_attacker'] += int(side == 0)
            v['own_loss_sum_pp'] += r['loss_pct'][side]
            v['enemy_loss_sum_pp'] += r['loss_pct'][1-side]
    require(all(v['as_attacker'] >= 2 for v in summary.values()), 'insufficient sides')
    for v in summary.values():
        for name in ('own', 'enemy'):
            v[name+'_loss_mean_pp'] = v[name+'_loss_sum_pp'] / v['battles']
    return summary
