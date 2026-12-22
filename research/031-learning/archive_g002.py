#!/usr/bin/env python3
"""Package only explicit battle evidence, never game assets or linked profiles."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import re
import tarfile
import tempfile


def pack_session(run, output):
    run = Path(run).resolve()
    output = Path(output).resolve()
    report_path = run / 'report.json'
    if report_path.is_symlink() or not report_path.is_file():
        raise ValueError('missing regular session report')
    report = json.loads(report_path.read_text())
    case = report['case']
    if not re.fullmatch(r'B\d+', case):
        raise ValueError('invalid case')
    names = ['report.json', 'battle/attempt.json', 'battle/input.args',
             'battle/input.packet', 'battle/console.log', 'battle/actions.txt',
             f'battle/{case}.packet', f'battle/{case}.result',
             'battle/cache/vcmi/VCMI_Client_log.txt',
             'battle/cache/vcmi/VCMI_Server_log.txt']
    output.mkdir(parents=True, exist_ok=True)
    dest = output / f'g002-human-{case}-{run.name}.tar.gz'
    manifest = {'schema': 1, 'case': case, 'session': run.name, 'files': {}, 'missing': []}
    fd, temp = tempfile.mkstemp(prefix='.g002-', suffix='.tar.gz', dir=output)
    os.close(fd)
    try:
        with tarfile.open(temp, 'w:gz') as archive:
            for name in names:
                path = run / name
                if not path.is_file() or path.is_symlink() or path.resolve() != path:
                    manifest['missing'].append(name)
                    continue
                raw = path.read_bytes()
                manifest['files'][name] = {'size': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}
                info = tarfile.TarInfo(name)
                info.size = len(raw)
                info.mode = 0o600
                archive.addfile(info, io.BytesIO(raw))
            raw = (json.dumps(manifest, indent=2, sort_keys=True) + '\n').encode()
            info = tarfile.TarInfo('manifest.json')
            info.size = len(raw)
            info.mode = 0o600
            archive.addfile(info, io.BytesIO(raw))
        with tarfile.open(temp, 'r:gz') as archive:
            if set(archive.getnames()) != set(manifest['files']) | {'manifest.json'}:
                raise ValueError('archive inventory mismatch')
            for name, meta in manifest['files'].items():
                raw = archive.extractfile(name).read()
                if len(raw) != meta['size'] or hashlib.sha256(raw).hexdigest() != meta['sha256']:
                    raise ValueError('archive verification failed: ' + name)
        os.replace(temp, dest)
    finally:
        Path(temp).unlink(missing_ok=True)
    print('G002_ARCHIVE', dest, flush=True)
    print('G002_ARCHIVE_FILES', len(manifest['files']), 'MISSING', manifest['missing'], flush=True)
    return dest


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--root', type=Path, required=True)
    p.add_argument('--report-sha', required=True)
    a = p.parse_args()
    root = a.root.resolve()
    matches = []
    for path in (root / 'g002-game').glob('*/report.json'):
        if path.is_file() and not path.is_symlink() and path.resolve() == path:
            if hashlib.sha256(path.read_bytes()).hexdigest() == a.report_sha:
                matches.append(path.parent)
    if len(matches) != 1:
        raise RuntimeError(f'expected one matching report, found {len(matches)}')
    pack_session(matches[0], root / 'g002-archives')


if __name__ == '__main__':
    main()
