"""Dual replay checks and measured global-decision interval labels."""
import hashlib


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def signature(row):
    return {k: v for k, v in row.items() if k not in ('graph_sha256', 'chosen')}


def replay_action(row, reference, turn, action):
    n = row['turn']
    if n > turn:
        return row['chosen']
    require(n <= len(reference) and signature(row) == signature(reference[n-1]),
            'dual prefix mismatch at turn '+str(n))
    chosen = action if n == turn else reference[n-1]['chosen']
    require(chosen in row['legal_ids'], 'forced action illegal')
    return chosen


def pick_roots(rows):
    result = []
    for side in (0, 1):
        eligible = [r for r in rows if r['side'] == side and
                    len(set(r['action_types'].values())) >= 2 and
                    any(k in (3, 4) for k in r['action_types'].values())]
        if not eligible:
            continue
        r = eligible[0]
        ids = r['legal_ids']
        chosen = r['chosen']
        alternatives = []
        # Distinct action classes first, then a different attack if available.
        for k in (3, 4, 2, 0, 1):
            pool = [a for a in ids if a != chosen and r['action_types'][str(a)] == k]
            if pool:
                alternatives.append(min(pool))
        result.append({'turn': r['turn'], 'side': side, 'baseline_action': chosen,
                       'actions': [chosen]+alternatives[:3]})
    return result


def intervals(rows, final, turn):
    require(1 <= turn <= len(rows), 'root not reached')
    root = rows[turn-1]
    side = root['side']
    initial = rows[0]['values']
    require(len(initial) == 2 and min(initial) > 0, 'initial values')
    def loss(values):
        return [100*(root['values'][i]-values[i])/initial[i] for i in (side, 1-side)]
    return {'side': side, 'turn': turn,
            'interval_loss_pct': {str(h): loss(rows[turn-1+h]['values'] if turn-1+h < len(rows) else final)
                                  for h in (1, 3, 5)},
            'terminal_loss_pct': [100*(initial[i]-final[i])/initial[i] for i in (side, 1-side)]}
