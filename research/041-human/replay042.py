#!/usr/bin/env python3
"""Prepare legacy Castle replay jobs; compare observed traces, not hidden RNG state."""
import argparse
import json
from pathlib import Path
from import_human041 import inspect, read_archive, digest, encoded, atomic, need

SAVE_SHA = 'f4a88fee04bd051cbdf7bcd21b5462cc7df6c7b5eeb86dc8e55d335b36fc35c4'
ARGS_SHA = 'e378d31f3b67e4b94b5c3c6aa3c52aa52166b0731388e38b5f5010dacbb88383'
PACKET_SHA = 'cf4592843a9f3fd03343f5e1c17fb96a8d4644ccf39919abc672c53d48028339'


def load(path):
    summary, rows = inspect(path)
    files = read_archive(path)
    need(summary['source_case'] == 'B13', 'pilot supports B13 only')
    need(digest(files['battle/input.args']) == ARGS_SHA, 'unexpected B13 args')
    need(digest(files['battle/input.packet']) == PACKET_SHA, 'unexpected B13 packet')
    actions = []
    for line in files['battle/actions.txt'].decode().splitlines():
        if line.startswith('ACTION '):
            actions.append([])
        elif line.startswith('HIT '):
            need(bool(actions), 'hit before first action')
            actions[-1].append(line)
    need(len(actions) == len(rows), 'action count')
    steps = []
    for row, hits in zip(rows, actions):
        step = {k: row[k] for k in ('step', 'side', 'actor', 'native_type', 'targets', 'stacks')}
        graph = row['graph']
        step.update(hits=hits, ai_request_sha256=graph['request_sha256'] if graph else None,
                    chosen=graph['chosen'] if graph else None,
                    legal_ids=graph['legal_ids'] if graph else None)
        steps.append(step)
    return dict(schema=1, battle_id=summary['battle_id'], model_sha256=summary['model_sha256'],
                engine=summary['engine'], source_case='B13', save_sha256=SAVE_SHA,
                args_sha256=ARGS_SHA, packet_sha256=PACKET_SHA,
                initial_proof_sha256=digest(files['battle/castle-initial.txt']),
                result_sha256=digest(files['battle/B13.result']), steps=steps,
                status='NEEDS_ENGINE_REPLAY', trainable=False)


def compare(a, b):
    """First observed divergence. Matching observations are not proof of restorable state."""
    for key in ('engine', 'source_case', 'model_sha256', 'save_sha256', 'args_sha256',
                'packet_sha256', 'initial_proof_sha256'):
        if a[key] != b[key]:
            return dict(status='DIVERGED', step=0, fields=[key])
    for i, (x, y) in enumerate(zip(a['steps'], b['steps']), 1):
        fields = [k for k in x if x[k] != y[k]]
        if fields:
            return dict(status='DIVERGED', step=i, fields=fields)
    if len(a['steps']) != len(b['steps']):
        return dict(status='DIVERGED', step=min(len(a['steps']), len(b['steps']))+1, fields=['length'])
    if a['result_sha256'] != b['result_sha256']:
        return dict(status='DIVERGED', step=len(a['steps'])+1, fields=['result_sha256'])
    return dict(status='OBSERVATIONS_MATCH', steps=len(a['steps']), full_state_verified=False)


def prepare(root, save):
    base = root/'data/factions/castle/human041'
    out = base/'replay042'; out.mkdir(parents=True, exist_ok=True)
    need(digest(save.read_bytes()) == SAVE_SHA, 'B13 save SHA256 mismatch')
    jobs = []
    for archive in sorted((base/'battles').glob('*/original.tar.gz')):
        plan = load(archive)
        need(plan['battle_id'] == archive.parent.name, 'battle directory identity')
        dest = out/(plan['battle_id']+'.json')
        raw = encoded(plan)
        if dest.exists(): need(dest.read_bytes() == raw, 'existing plan changed')
        else: atomic(dest, raw)
        jobs.append(dict(battle_id=plan['battle_id'], plan_sha256=digest(raw),
                         archive_sha256=digest(archive.read_bytes()), steps=len(plan['steps']),
                         ai_graph_checks=sum(s['ai_request_sha256'] is not None for s in plan['steps'])))
        print('REPLAY042_PREPARED', plan['battle_id'], len(plan['steps']), flush=True)
    need(jobs, 'no imported B13 games')
    report = dict(schema=1, jobs=jobs, save_sha256=SAVE_SHA,
                  positions=sum(j['steps'] for j in jobs),
                  ai_graph_checks=sum(j['ai_graph_checks'] for j in jobs),
                  replay_verified=0, training_labels=0)
    atomic(out/'report.json', encoded(report))
    print('REPLAY042_READY', json.dumps(report), flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest='cmd', required=True)
    a = sub.add_parser('prepare'); a.add_argument('--root', type=Path, required=True)
    a.add_argument('--save', type=Path, required=True)
    b = sub.add_parser('compare'); b.add_argument('reference', type=Path); b.add_argument('candidate', type=Path)
    args = p.parse_args()
    if args.cmd == 'prepare':
        prepare(args.root.resolve(), args.save)
        return 0
    result = compare(load(args.reference), load(args.candidate))
    print(json.dumps(result))
    return int(result['status'] != 'OBSERVATIONS_MATCH')


if __name__ == '__main__': raise SystemExit(main())
