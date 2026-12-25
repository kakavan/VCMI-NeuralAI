"""Shared paths, candidate menu and pre-action features. No outcome is read here."""
import gzip
import hashlib
import json
import os
import sys
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
for _p in ('035-castle', '033-learning', '026-gym-audit', '036-progress'):
    sys.path.insert(0, str(HERE.parent / _p))

import warmfit as W  # noqa: E402
from warmfit import T, require  # noqa: E402
from canonical031 import normalize  # noqa: E402
from castle_tactics007 import NAMES as TACTIC_NAMES, tactics  # noqa: E402
from action_features033 import action_features  # noqa: E402

# Seeds for confirming rules. Self-play starts at 390001, the exam at 790001, holdout at 890001.
CONFIRM_SEED = 690001
EXCHANGE = ('exchange_available', 'attacker_self_hp', 'attacker_bf_hp', 'defender_self_hp',
            'defender_bf_hp', 'net_value')
ACTION_FEATURES = tuple(TACTIC_NAMES) + EXCHANGE + ('pred_enemy_loss', 'pred_own_loss')
CONTEXT_FEATURES = ('round', 'own_value', 'enemy_value', 'actor_value', 'actor_is_shooter')
TYPES = {0: 'wait', 1: 'defend', 2: 'move', 3: 'melee', 4: 'shoot'}


def out_dir(root, run):
    require(run.replace('-', '').replace('_', '').isalnum(), 'run name')
    return Path(root).resolve() / 'data/factions/castle/qwen050' / run


def dump(path, obj):
    path = Path(path)
    tmp = path.with_name(path.name + '.tmp')
    tmp.write_text(json.dumps(obj, indent=1, ensure_ascii=False, allow_nan=False) + '\n')
    os.replace(tmp, path)


def load(path):
    return json.loads(Path(path).read_text())


def empty_history():
    return {s: {'seeds': set(), 'roots': set()} for s in ('train', 'test')}


def history(base):
    """Every battle seed and root state ever used as train or test, across all runs."""
    seen = empty_history()
    registry = base / 'history.json'
    if registry.exists():
        for split, kinds in load(registry).items():
            for kind, values in kinds.items():
                seen[split][kind] |= set(values)
    for path in base.glob('*/positions.json'):
        for p in load(path):
            seen[p['split']]['seeds'].add(p['seed'])
            seen[p['split']]['roots'].add(p['root'])
    return seen


def remember(base, seen, positions):
    """Kept in its own file as well, so removing a run folder does not free its test battles."""
    for p in positions:
        seen[p['split']]['seeds'].add(p['seed'])
        seen[p['split']]['roots'].add(p['root'])
    dump(base / 'history.json', {s: {k: sorted(v) for k, v in kinds.items()} for s, kinds in seen.items()})


def digest_json(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def menu(ids, kinds, tactical, forecast, baseline):
    """Untested alternatives, built like castle_qwen010.menu_for: best forecast per type plus
    the extreme of three geometric proxies. At most 8. The baseline itself is excluded."""
    options = [i for i, a in enumerate(ids) if a != baseline]
    if not options:
        return []
    chosen = []
    for k in range(5):
        pool = [i for i in options if kinds[ids[i]] == k]
        if pool:
            chosen.append(max(pool, key=lambda i: (float(forecast[i][8]), -float(forecast[i][9]), -ids[i])))
    for name in ('near_ally_value', 'shooter_cover_gain', 'closing_distance'):
        j = TACTIC_NAMES.index(name)
        i = max(options, key=lambda i: (float(tactical[i][j]), -ids[i]))
        if i not in chosen:
            chosen.append(i)
    return [ids[i] for i in chosen]


def features(graph, row, forecast, actions):
    """Named features of the given legal actions, computed only from the decision state."""
    ids = row['legal_ids']
    kinds = {int(k): v for k, v in row['action_types'].items()}
    tactical = tactics(graph, row)
    exchange = action_features(graph, kinds)
    out = {}
    for a in actions:
        i = ids.index(a)
        values = dict(zip(TACTIC_NAMES, (float(v) for v in tactical[i])))
        values.update(zip(EXCHANGE, (float(v) for v in exchange[graph['active_action_ids'].index(a)][:6])))
        values['pred_enemy_loss'] = float(forecast[i][8])
        values['pred_own_loss'] = float(forecast[i][9])
        out[str(a)] = {'type': kinds[a], 'features': {k: round(v, 4) for k, v in values.items()}}
    unit = np.asarray(graph['nodes']['Unit'], dtype=np.float32)
    actor = int(np.flatnonzero(unit[:, 3] == 1)[0])
    side = row['side']
    context = {'round': row['round'], 'own_value': row['values'][side], 'enemy_value': row['values'][1 - side],
               'actor_value': round(float(unit[actor, 0]), 4), 'actor_is_shooter': int(unit[actor, 1] > 0)}
    return context, out


def read_graph(battle, row):
    with gzip.open(Path(battle) / f"graph-{row['turn']:04d}.json.gz", 'rb') as f:
        raw = f.read()
    require(hashlib.sha256(raw).hexdigest() == row['graph_sha256'], 'graph hash')
    norm = normalize(raw)
    require(hashlib.sha256(norm).hexdigest() == row['canonical_sha256'], 'canonical graph hash')
    return json.loads(norm)


def rows_of(battle):
    return [json.loads(line) for line in (Path(battle) / 'decisions.jsonl').read_text().splitlines()]


def better(a, b):
    """(enemy_loss, own_loss): more enemy loss first, then less own loss."""
    return (a[0], -a[1]) > (b[0], -b[1])


def interval(by_group, draws=4000, seed=37):
    """Mean and 95% bootstrap interval; rows of one source battle stay together."""
    values = [np.asarray(v, dtype=np.float64) for _, v in sorted(by_group.items())]
    sums = np.array([v.sum() for v in values])
    counts = np.array([len(v) for v in values])
    rng = np.random.default_rng(seed)
    pick = rng.integers(0, len(values), (draws, len(values)))
    means = sums[pick].sum(1) / counts[pick].sum(1)
    return float(sums.sum() / counts.sum()), [float(np.quantile(means, .025)), float(np.quantile(means, .975))]
