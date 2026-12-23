"""Frozen G0031 B continuation with broader own-loss tie window."""
import numpy as np

POLICY = 'G0031B_MARGIN025'
MARGIN = .025

def choose(original, row, previous, z, tactical):
    ids = row['legal_ids']
    if not ids or z.ndim != 2 or z.shape[0] != len(ids) or z.shape[1] < 10 or not np.isfinite(z[:, 8:10]).all():
        raise ValueError('invalid continuation forecast')
    if row['round'] >= 18 or (len(previous) >= 8 and all(r['values'] == row['values'] for r in previous[-8:])):
        return original(row, previous, z, tactical)
    best = float(z[:, 8].max())
    pool = [i for i in range(len(ids)) if best - float(z[i, 8]) <= MARGIN]
    return int(ids[min(pool, key=lambda i: (float(z[i, 9]), ids[i]))])
