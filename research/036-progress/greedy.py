"""The live decision rule without exploration: coordinator argmax plus the progress guard."""
from castle_tactics007 import choose_progress


def greedy(row, previous, z, tactical):
    ids = row['legal_ids']
    kind = {int(k): v for k, v in row['action_types'].items()}
    best = float(z[:, 8].max())
    pool = [i for i in range(len(ids)) if best - float(z[i, 8]) <= .005]
    action = ids[min(pool, key=lambda i: (float(z[i, 9]), ids[i]))]
    if row['round'] >= 18 or (len(previous) >= 8 and all(r['values'] == row['values'] for r in previous[-8:])):
        forced = choose_progress(ids, kind, tactical, z)
        if forced is not None:
            action = forced
    return int(action)
