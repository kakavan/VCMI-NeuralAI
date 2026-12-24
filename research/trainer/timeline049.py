#!/usr/bin/env python3
"""R21: read-only audit of a completed R20 branch; no engine or model changes."""
import argparse
import collections
import hashlib
import io
import json
from pathlib import Path
import re
import tarfile
import time

KINDS = ('battle', 'units', 'randomizer')
PIN = '4f46dbfa88638434c94afe2d2b5b1ff132289c6b3786caad08982e7c9e52e61b'

def need(ok, msg):
    if not ok:
        raise ValueError(msg)

def digest(raw):
    return hashlib.sha256(raw).hexdigest()

def desc(raw):
    return [len(raw), digest(raw)]

def encoded(data):
    return (json.dumps(data, sort_keys=True, indent=2) + '\n').encode()

def actions(raw):
    return [line for line in raw.decode().splitlines() if line.startswith('ACTION ')]

def audit(read, raw_available=True):
    original_report = read('report.json')
    need(digest(original_report) == PIN, 'unexpected R20.1 report')
    report = json.loads(original_report)
    need(report['status'] == 'FREE049_PASS' and report['terminal'], 'source not approved')
    raw, branch, decisions = (read(n) for n in ('battle/actions.txt', 'branch-actions.txt', 'branch-decisions.jsonl'))
    for key, data in zip(('raw_action_sha256', 'branch_sha256', 'decisions_sha256'), (raw, branch, decisions)):
        need(digest(data) == report[key], 'source hash: ' + key)
    a, b = actions(raw), actions(branch)
    need(len(a) == 73 and len(b) == 71 and a[2:] == b, 'branch action coverage')
    need(len(decisions.splitlines()) == 31, 'AI decision coverage')
    for i, line in enumerate(a, 1):
        base = f'snapshots/{i}/'
        need(read(base+'accepted.txt') == b'1\n', 'acceptance ' + str(i))
        before = read(base+'before.txt').decode().splitlines()
        need(len(before) == 2 and 'ACTION '+before[1]+' valid=1' == line.split(' | ', 1)[0], 'native action identity '+str(i))
    rows = []
    for step, line in enumerate(b, 1):
        native = step+2
        source = 1 if step == 1 else native
        base = f'snapshots/{source}/'
        rnd, actor = map(int, read(base+'before.txt').decode().splitlines()[0].split())
        units = {}
        for l in read(base+'units.txt').decode().splitlines():
            uid, side, count, pos, first, hp = map(int, l.split())
            need(uid not in units and 0 <= uid < 14 and side == uid//7 and count >= 0 and hp >= 0, 'unit identity')
            units[uid] = [side, count, pos, first, hp]
        need(set(units) == set(range(14)) and units[actor][1] > 0, 'unit coverage or actor')
        logged = {}
        for l in line.split(' | ')[1:]:
            m = re.fullmatch(r'(\d+):([01]):[^:]+:[^:]+:(\d+)@(-?\d+)', l)
            need(m is not None, 'action stack syntax')
            uid, side, count, pos = map(int, m.groups())
            need(uid not in logged, 'duplicate action stack')
            logged[uid] = [side, count, pos]
        need(logged == {uid: u[:3] for uid,u in units.items()}, 'pre-action unit mismatch '+str(step))
        need(f"stackNumber '{actor}'" in line.split(' | ',1)[0], 'active actor')
        row = dict(step=step, native_action=native, snapshot=source, round=rnd, actor=actor,
                   living=sorted(uid for uid,u in units.items() if u[1]), units=units)
        if raw_available:
            row['blobs'] = {}
            for k in KINDS:
                data = read(base+k+'.bin')
                need(0 < len(data) <= 64*1024**2, 'snapshot size')
                row['blobs'][k] = desc(data)
            if step == 1:
                need(row['blobs'] == report['commit_checks']['root'], 'committed root mismatch')
        rows.append(row)
    humans = [r for r in rows if r['actor'] < 7]
    need(len(humans) == 40, 'human root coverage')
    counts = collections.Counter()
    pairs = []
    for j, current in enumerate(humans):
        for source in humans[:j]:
            if source['round'] != current['round']:
                category = 'cross_round'
            elif source['living'] != current['living']:
                category = 'living_set_changed'
            elif len(source['living']) != 14:
                category = 'dead_stacks_present'
            else:
                category = 'restricted_candidate'
            counts[category] += 1
            pair = dict(source=source['step'], current=current['step'], category=category)
            if raw_available and category == 'restricted_candidate':
                pair['battle_bytes_equal'] = source['blobs']['battle'] == current['blobs']['battle']
                pair['same_actor'] = source['actor'] == current['actor']
            pairs.append(pair)
    return dict(status='TIMELINE049_PASS', source_report_sha256=PIN, raw_inventory=raw_available,
                training_labels=0, restore_verified=False, branch_actions=len(rows), human_positions=len(humans),
                rounds=dict(collections.Counter(r['round'] for r in rows)), pair_counts=dict(counts), rows=rows, pairs=pairs)

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--session', type=Path, required=True)
    a = p.parse_args(); session = a.session.resolve()
    need(session.is_dir() and session.parent.name == 'castle-commit049', 'session path')
    root = session.parent.parent
    out = root/'archives'/f'timeline049-{time.strftime("%Y%m%d-%H%M%S")}-{time.time_ns()}.tar.gz'
    def read(name):
        path = session/name
        need(path.resolve().is_relative_to(session) and not path.is_symlink() and path.is_file(), 'missing or unsafe: '+name)
        return path.read_bytes()
    try:
        result = audit(read)
    except Exception as e:
        result = dict(status='TIMELINE049_FAILED', error=repr(e), source_report_sha256=PIN, restore_verified=False)
    raw = encoded(result)
    manifest = encoded(dict(exit_code=int(result['status']!='TIMELINE049_PASS'), files=[dict(path='report.json', bytes=len(raw), sha256=digest(raw))]))
    with tarfile.open(out, 'x:gz') as t:
        for name, data in [('report.json',raw),('manifest.json',manifest)]:
            info=tarfile.TarInfo(name); info.size=len(data); t.addfile(info,io.BytesIO(data))
    with tarfile.open(out,'r:gz') as t:
        need(t.extractfile('report.json').read()==raw and t.extractfile('manifest.json').read()==manifest, 'archive verification')
    print(result['status'], result.get('pair_counts',result.get('error')), flush=True)
    print('SEND THIS FILE:',out,flush=True)
    print('Bytes:',out.stat().st_size,'SHA256:',digest(out.read_bytes()),flush=True)
    return int(result['status']!='TIMELINE049_PASS')
if __name__ == '__main__':
    raise SystemExit(main())
