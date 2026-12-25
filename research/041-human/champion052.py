#!/usr/bin/env python3
"""A-only independent examination, using the previously verified exam runner."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

REVIEW = '91c2aa8e48bf424ceabec14520a1246ad65ea249'
HASHES = {'g20': '4b3414160171844d3d564c645dfc79a5c1c88cdefcc7a7ea86767a6d1e60766a',
          'cold18': '9e37af5006c749dc0a942e0305f65b6b5e2a3ece24ba0be61ac9fb5294f1e3d6'}
FIRST = 1990501
SEEDS = list(range(FIRST, FIRST + 16))
OPPONENTS = ('attack_first', 'retaliation_aware', 'frozen')


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def audit(z):
    need(z['weights_sha256'] == {n + '/A': h for n, h in HASHES.items()}, 'weights identity')
    need(z['seeds'] == SEEDS and z['reference'] == 'g20', 'exam identity')
    rows = z['battles']
    keys = [(r['candidate'], r['team'], r['opponent'], r['seed'], r['side']) for r in rows]
    expected = {(n, 'A', o, s, k) for n in HASHES for o in OPPONENTS for s in SEEDS for k in (0, 1)}
    need(len(keys) == len(set(keys)) == 192 and set(keys) == expected, 'exam coverage')
    comparisons = [r for r in z['primary_comparisons'] if r['team'] == 'A']
    need(len(comparisons) == 1 and comparisons[0]['candidate'] == 'cold18' and comparisons[0]['reference'] == 'g20', 'comparison identity')
    v = comparisons[0]
    caps = sum(r['status'] != 'COMPLETE' for r in rows)
    need(v['verdict'] in ('BETTER', 'WORSE', 'INCONCLUSIVE'), 'verdict')
    need(not (caps or z['initial_mismatch_seeds']) or v['verdict'] == 'INCONCLUSIVE', 'unsafe verdict')
    return dict(status='CHAMPION052_COMPLETE', scope='fixed Castle formation, team A only',
                terminal=len(rows)-caps, planned=192, capped=caps, primary=v, promotion=False)


def resources(root, minimum_ram=8):
    need(shutil.disk_usage(root).free >= 100 * 1024**3, '100 GiB disk reserve')
    mem = int(next(x.split()[1] for x in Path('/proc/meminfo').read_text().splitlines() if x.startswith('MemAvailable:')))
    need(mem >= minimum_ram * 1024**2, 'RAM reserve')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for key in ('root', 'review', 'out'):
        p.add_argument('--' + key, type=Path, required=True)
    a = p.parse_args()
    resources(a.root, 24)
    need(subprocess.check_output(['git', '-C', str(a.review), 'rev-parse', 'HEAD'], text=True).strip() == REVIEW, 'reviewer pin')
    need(not subprocess.check_output(['git', '-C', str(a.review), 'status', '--porcelain', '--untracked-files=no'], text=True).strip(), 'modified reviewer checkout')
    sys.path.insert(0, str(a.review / 'research/036-progress'))
    import exam
    import warmfit as W
    import castle_pilot011 as P
    a.out.mkdir(parents=True, exist_ok=False)
    state = W.state_dir(a.root)
    # Only the historical A candidates are compared. B remains unchanged.
    inputs = {'g20': W.find_by_sha(state, HASHES['g20']),
              'cold18': a.root / 'data/factions/castle/progress036/night-r1-20261224-235838-31811/pairs/cold18/A/weights.json'}
    for name, src in inputs.items():
        need(sha(src) == HASHES[name], 'source hash ' + name)
        dest = a.out / 'candidates' / name / 'A/weights.json'
        dest.parent.mkdir(parents=True)
        shutil.copy2(src, dest)
        need(sha(dest) == HASHES[name], 'copy hash ' + name)
    # Avoid previously used exam seed blocks. Existing reports remain untouched.
    for folder in ('progress036', 'champion040'):
        for path in (a.root / 'data/factions/castle' / folder).rglob('manifest.json'):
            old = json.loads(path.read_text()).get('seeds', [])
            if isinstance(old, list):
                need(not set(SEEDS).intersection(s for s in old if type(s) is int), 'seed collision: ' + str(path))
    W.TEAMS = ('A',)
    W.out_dir = lambda root: a.out
    exam.SEEDS = {'holdout': FIRST}
    original_strength = exam.paired_strength
    def only_a(rows, reference, interval):
        z = original_strength(rows, reference, interval)
        z['primary_comparisons'] = [r for r in z['primary_comparisons'] if r['team'] == 'A']
        return z
    exam.paired_strength = only_a
    original_invoke = P.L.invoke
    def guarded(*args, **kwargs):
        resources(a.root)
        return original_invoke(*args, **kwargs)
    P.L.invoke = guarded
    sys.argv = ['exam.py', '--root', str(a.root), '--run', 'champion052', '--set', 'holdout', '--seeds', '16', '--workers', '8']
    for name in HASHES:
        sys.argv += ['--candidate', name + '=dir:' + str(a.out / 'candidates' / name)]
    need(exam.main() == 0, 'exam incomplete')
    path = a.out / 'holdout-champion052/report.json'
    result = audit(json.loads(path.read_text()))
    for name, src in inputs.items():
        need(sha(src) == HASHES[name], 'source changed ' + name)
    result['report_sha256'] = sha(path)
    (a.out / 'summary.json').write_text(json.dumps(result, indent=2) + '\n')
    print('CHAMPION052_SUMMARY', json.dumps(result, sort_keys=True), flush=True)


if __name__ == '__main__':
    main()
