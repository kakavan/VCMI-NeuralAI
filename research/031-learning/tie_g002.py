"""G002C1 selection: numerical near-ties, not a training objective."""
import torch

EPS = 1e-5


def select(pred, ids):
    if pred.ndim != 2 or pred.shape != (len(ids), 6) or not len(ids) or not torch.isfinite(pred).all():
        raise ValueError('invalid prediction')
    enemy = (pred[:, 0] + pred[:, 3]) / 2
    own = (pred[:, 1] + pred[:, 4]) / 2
    mask = enemy.max() - enemy <= EPS
    own_best = own[mask].min()
    eligible = mask & (own - own_best <= EPS)
    return int(ids[eligible].min())
