#!/usr/bin/env python3
"""Item 1: do retrainings on the SAME corpus choose different actions? No battles, read-only."""
import argparse
import gzip
import hashlib
import itertools
import json
from collections import defaultdict
from pathlib import Path
import numpy as np

import warmfit as W
from warmfit import T, require
from greedy import greedy
from canonical031 import normalize
from castle_tactics007 import tactics


def positions(root, team, limit, seed=36):
    """Baseline-battle positions of one team with a real choice, newest batches first."""
    base = Path(root).resolve() / 'data/factions/castle/counterfactuals'
    journals=[]
    for summary in W.state_dir(root).glob('*/summary.json'):
        for entry in json.loads(summary.read_text())['batches']:
            if entry['status']!='TRAINED':continue
            batch=Path(entry['batch'])
            for seed in entry['accepted_seeds']:
                journal=batch/f'seed-{seed}'/f'{seed}-baseline/battle/decisions.jsonl'
                if journal.is_file():journals.append(journal)
    journals=sorted(set(journals),key=lambda p:p.stat().st_mtime,reverse=True)[:64]
    found = []
    for path in journals:
        rows = [json.loads(line) for line in path.read_text().splitlines()]
        found += [(path.parent, rows, j) for j, r in enumerate(rows)
                  if r['policy'] == team and len(r['legal_ids']) > 1]
    require(found, f'no positions for team {team} under {base}')
    keep = np.random.default_rng(seed).choice(len(found), min(limit, len(found)), replace=False)
    return [found[i] for i in sorted(keep)]


def load_position(folder, rows, j):
    row = rows[j]
    with gzip.open(folder / f"graph-{row['turn']:04d}.json.gz", 'rb') as f:
        raw = f.read()
    require(hashlib.sha256(raw).hexdigest() == row['graph_sha256'], 'graph hash')
    norm=normalize(raw)
    require(hashlib.sha256(norm).hexdigest()==row['canonical_sha256'],'canonical graph hash')
    graph = json.loads(norm)
    return graph, row, rows[:j]


def disagreement(choices):
    """Mean share of positions where two of the models pick different actions."""
    pairs = list(itertools.combinations(choices, 2))
    return float(np.mean([np.mean(np.asarray(choices[a]) != np.asarray(choices[b])) for a, b in pairs]))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root', type=Path, required=True)
    p.add_argument('--seeds', type=int, default=3)
    p.add_argument('--positions', type=int, default=600)
    a = p.parse_args()
    require(a.seeds >= 2 and a.positions >= 1, 'arguments')
    state = W.state_dir(a.root)
    meta = W.latest(state)
    n = meta['generation']
    report = {'generation': n, 'seeds': a.seeds, 'teams': {}}
    for i, team in enumerate(W.TEAMS):
        x, y, g = W.corpus(state, meta, team)
        prev = T.load(W.generation_weights(state, n - 1, team))
        models = {'previous': prev, 'current': T.load(state / meta['teams'][team]['model'])}
        for k in range(a.seeds):
            seed = 360000 + 100 * k + 100000 * i
            models[f'cold{k}'] = W.train_from(x, y, g, seed)
            models[f'warm{k}'] = W.train_from(x, y, g, seed, prev, W.WARM_EPOCHS, W.WARM_LR)
            print('PROBE_TRAINED', team, 'seed', k, flush=True)
        choices = defaultdict(list)
        picked = positions(a.root, team, a.positions)
        for item in picked:
            graph, row, before = load_position(*item)
            features = T.matrix(graph, row)
            tactical = tactics(graph, row)
            for name, model in models.items():
                choices[name].append(greedy(row, before, T.forecasts(features, model), tactical))
        cold = {f'cold{k}': choices[f'cold{k}'] for k in range(a.seeds)}
        warm = {f'warm{k}': choices[f'warm{k}'] for k in range(a.seeds)}
        differ = lambda u, v: float(np.mean(np.asarray(u) != np.asarray(v)))
        report['teams'][team] = {
            'positions': len(picked), 'examples': len(x),
            'cold_seed_disagreement': disagreement(cold),
            'warm_seed_disagreement': disagreement(warm),
            'previous_vs_current': differ(choices['previous'], choices['current']),
            'previous_vs_cold': float(np.mean([differ(choices['previous'], v) for v in cold.values()])),
            'previous_vs_warm': float(np.mean([differ(choices['previous'], v) for v in warm.values()]))}
        print('PROBE', team, json.dumps(report['teams'][team]), flush=True)
    out = W.out_dir(a.root)
    out.mkdir(parents=True, exist_ok=True)
    path = out / f'seed-probe-G{n:04d}.json'
    path.write_text(json.dumps(report, indent=2) + '\n')
    print('REPORT', path)


if __name__ == '__main__':
    main()
