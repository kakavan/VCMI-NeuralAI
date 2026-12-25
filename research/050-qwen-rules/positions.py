#!/usr/bin/env python3
"""Step 1: choose decision positions before any alternative outcome is known."""
import argparse
import fcntl
import hashlib
import subprocess
from pathlib import Path
import numpy as np

import common as C
from common import W, require

CODE = ('research/035-castle', 'research/033-learning', 'research/026-gym-audit')


def split_of(seed):
    """Whole source battles go to one split, so a test battle never informs a rule."""
    return 'test' if int(hashlib.sha256(f'split050:{seed}'.encode()).hexdigest()[:8], 16) % 5 < 2 else 'train'


def compatible(commit, cache={}):
    """Replay needs the recording code to equal this checkout."""
    if commit not in cache:
        cache[commit] = subprocess.run(['git', '-C', str(C.HERE.parents[1]), 'diff', '--quiet', commit, 'HEAD',
                                        '--', *CODE]).returncode == 0
    return cache[commit]


def source_battles(root):
    """Baseline battles whose code and both model files are still available."""
    state = W.state_dir(root)
    weights = {}
    for p in state.rglob('weights.json'):
        weights.setdefault(C.T.digest(p), p)
    base = Path(root).resolve() / 'data/factions/castle/counterfactuals'
    found = []
    for report_path in sorted(base.glob('CASTLE-008-*/report.json')):
        report = C.load(report_path)
        if report.get('status') != 'CASTLE_POLICY_COLLECTION_COMPLETE' or not compatible(report['task_commit']):
            continue
        shas = report['model_sha256']
        if not all(shas[t] in weights for t in ('A', 'B')):
            continue
        for seed in report['accepted_seeds']:
            battle = report_path.parent / f'seed-{seed}' / f'{seed}-baseline/battle'
            if (battle / 'decisions.jsonl').is_file() and (battle / 'result.json').is_file():
                found.append({'battle': str(battle), 'seed': seed, 'policies': report['policy_plan'][str(seed)],
                              'models': {t: str(weights[shas[t]]) for t in ('A', 'B')}, 'model_sha256': shas})
    return found


def select(sources, count, seed=37, per_battle=2, history=None):
    """Random battle, random turn: 60% train and 40% test. Only the turn's own state is used."""
    rng = np.random.default_rng(seed)
    quota = {'train': count - count * 2 // 5, 'test': count * 2 // 5}
    chosen, seen = [], set()
    history = history or C.empty_history()
    order = [sources[i] for i in rng.permutation(len(sources))]
    for _ in range(per_battle):
        for source in order:
            split = split_of(source['seed'])
            other = 'test' if split == 'train' else 'train'
            if source['seed'] in history[other]['seeds'] or quota[split] == 0:
                continue
            rows = C.rows_of(source['battle'])
            used = {p['turn'] for p in chosen if p['battle'] == source['battle']}
            eligible = [r for r in rows if len(r['legal_ids']) > 1 and r['turn'] not in used and not r.get('explore')
                        and not r.get('inactivity_guard')
                        and r['canonical_sha256'] not in seen
                        # One formation: different battles can pass through the same state.
                        and r['canonical_sha256'] not in history[other]['roots']]
            if not eligible:
                continue
            row = eligible[int(rng.integers(len(eligible)))]
            position = build(source, rows, row)
            if position is None:
                continue
            position['split'] = split
            chosen.append(position)
            seen.add(row['canonical_sha256'])
            quota[split] -= 1
    require(not any(quota.values()), f'not enough compatible battles, still needed {quota}')
    return chosen


def build(source, rows, row):
    kinds = {int(k): v for k, v in row['action_types'].items()}
    alternatives = C.menu(row['legal_ids'], kinds, row['tactical'], row['forecast'], row['chosen'])
    if not alternatives:
        return None
    graph = C.read_graph(source['battle'], row)
    context, actions = C.features(graph, row, row['forecast'], alternatives + [row['chosen']])
    return {'id': f"{source['seed']}-t{row['turn']}", 'battle': source['battle'], 'seed': source['seed'],
            'turn': row['turn'], 'side': row['side'], 'team': row['policy'], 'policies': source['policies'],
            'models': source['models'], 'model_sha256': source['model_sha256'], 'root': row['canonical_sha256'],
            'baseline': row['chosen'], 'alternatives': alternatives, 'context': context, 'actions': actions}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root', type=Path, required=True)
    p.add_argument('--run', required=True)
    p.add_argument('--count', type=int, default=100)
    a = p.parse_args()
    out = C.out_dir(a.root, a.run)
    require(not (out / 'positions.json').exists(), 'positions are frozen for this run; choose another --run')
    sources = source_battles(a.root)
    print('SOURCES', len(sources), 'compatible baseline battles', flush=True)
    out.parent.mkdir(parents=True, exist_ok=True)
    with (out.parent / 'history.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)  # two selections must not split one state both ways
        history = C.history(out.parent)
        chosen = select(sources, a.count, history=history)
        out.mkdir(parents=True, exist_ok=True)
        C.dump(out / 'positions.json', chosen)
        C.remember(out.parent, history, chosen)
    print('POSITIONS', len(chosen), 'train', sum(x['split'] == 'train' for x in chosen),
          'test', sum(x['split'] == 'test' for x in chosen),
          'alternative battles', sum(len(x['alternatives']) for x in chosen), '->', out / 'positions.json')


if __name__ == '__main__':
    main()
