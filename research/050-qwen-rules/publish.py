#!/usr/bin/env python3
"""Push compact JSON reports of one run to the research-results branch. Never weights or raw graphs."""
import argparse
import json
from pathlib import Path

import common as C
import castle_publish009 as pub

NAMES = ('positions.json', 'reseed-check.json', 'table.json', 'compare.json', 'engine-cost.json', 'select-*.json',
         'rules-round*.json', 'confirm-*/report.json', 'bench-*.json')


def scrub(obj, root):
    """Replace the local project path, so published files do not expose it."""
    if isinstance(obj, str):
        return obj.replace(str(root), '$ROOT')
    if isinstance(obj, list):
        return [scrub(v, root) for v in obj]
    if isinstance(obj, dict):
        return {k: scrub(v, root) for k, v in obj.items()}
    return obj


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root', type=Path, required=True)
    p.add_argument('--run', required=True)
    a = p.parse_args()
    out = C.out_dir(a.root, a.run)
    pub.PREFIX = 'research/qwen050'
    for name in ('memory', 'ledger'):
        source = out.parent / f'{name}.jsonl'
        if source.exists():
            raw = source.read_bytes().replace(str(a.root.resolve()).encode(), b'$ROOT')
            remote = f'{pub.PREFIX}/{a.run}/{name}-{pub.digest(raw)[:8]}.jsonl'
            print('PUBLISHED', pub.publish(C.HERE, remote, raw), remote, flush=True)
    for pattern in NAMES:
        for path in sorted(out.glob(pattern)):
            content = scrub(C.load(path), a.root.resolve())
            raw = (json.dumps(content, sort_keys=True, ensure_ascii=False) + '\n').encode()
            # Content-addressed names: a changed report gets a new file, nothing is overwritten.
            name = str(path.relative_to(out)).replace('/', '-')[:-5]
            remote = f'{pub.PREFIX}/{a.run}/{name}-{pub.digest(raw)[:8]}.json'
            print('PUBLISHED', pub.publish(C.HERE, remote, raw), remote, flush=True)


if __name__ == '__main__':
    main()
