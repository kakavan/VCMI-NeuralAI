"""Outcome regression plus within-position action ranking, no heuristic labels."""
import torch
import torch.nn.functional as F


def rank_term(pred, target, eligible):
    actual = target[:, None] - target[None, :]
    estimated = pred[:, None] - pred[None, :]
    weight = actual.abs() * eligible.to(actual.dtype)
    terms = F.softplus(-actual.sign() * estimated / 0.05)
    return (weight * terms).sum() / weight.sum().clamp_min(1e-8)


def objective(pred, target):
    enemy = (target[:, 0] + target[:, 3]) / 2
    own = (target[:, 1] + target[:, 4]) / 2
    pred_enemy = (pred[:, 0] + pred[:, 3]) / 2
    pred_own = (pred[:, 1] + pred[:, 4]) / 2
    diff = (enemy[:, None] - enemy[None, :]).abs()
    enemy_rank = rank_term(pred_enemy, enemy, diff > 0.01)
    own_rank = rank_term(-pred_own, -own, (diff <= 0.01) & ((own[:, None] - own[None, :]).abs() > 0.01))
    return F.mse_loss(pred, target) + 0.1 * enemy_rank + 0.05 * own_rank
