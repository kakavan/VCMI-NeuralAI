#!/usr/bin/env python3
"""Direct graphical G002 compatibility trial in the existing trainer021.
Human attacker / experimental G002 defender. Separate profile and attempt logs.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import shutil
import sys
import time
from archive_g002 import pack_session

MODEL_SHA = '844471d44525e3f80fd8d5c0f0f7db052bf877a6250eb6069f868d8a1070c4d6'
MODEL = 'G002-attacker.onnx'


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def dump(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n')


def stage_profile(original, dest, model):
    require(sha(model) == MODEL_SHA, 'G002 model hash mismatch')
    src_data = original / 'data/vcmi'
    src_cfg = original / 'config/vcmi'
    data = dest / 'data/vcmi'
    cfg = dest / 'config/vcmi'
    mods = data / 'Mods'
    mods.mkdir(parents=True)
    cfg.mkdir(parents=True)
    for name in ('settings.json', 'modSettings.json'):
        shutil.copy2(src_cfg / name, cfg / name)
    for name in ('Data', 'Mp3'):
        source = src_data / name
        if source.exists():
            (data / name).symlink_to(source.resolve(), target_is_directory=True)
    source_mods = src_data / 'Mods'
    mmai = source_mods / 'mmai'
    require(mmai.is_dir(), 'MMAI mod missing from trainer profile')
    for entry in source_mods.iterdir():
        if entry.name != 'mmai':
            (mods / entry.name).symlink_to(entry.resolve(), target_is_directory=entry.is_dir())
    private = mods / 'mmai'
    shutil.copytree(mmai, private, symlinks=False)
    # Never edit a linked original config or model. Only the private copy is changed.
    configs = [p for p in private.rglob('*') if p.is_file() and p.name.lower() == 'mmai-settings.json']
    require(len(configs) == 1, 'expected exactly one private MMAI settings file')
    config = configs[0]
    models = private / 'models'
    require(models.is_dir() and (models / 'attacker-pdpspars-202610132318.onnx').is_file(), 'unexpected MMAI model directory')
    target = models / MODEL
    require(not target.exists(), 'G002 already exists in copied mod')
    shutil.copy2(model, target)
    require(sha(target) == MODEL_SHA, 'copied G002 hash mismatch')
    dump(config, {
        'models': {'attacker': 'attacker-pdpspars-202610132318.onnx',
                   'attacker.siege': 'attacker-pdpspars-202610132318.onnx',
                   'defender': MODEL, 'defender.siege': MODEL},
        'fallback': 'BattleAI', 'fallbackValueThreshold': -1.4,
        'shootActionWeight': 1.0, 'useCreatureSpells': False,
        'temperature': 0.0, 'seed': 31001,
    })
    return config, target


def observe(attempt):
    paths = [attempt / 'console.log', attempt / 'cache/vcmi/VCMI_Client_log.txt']
    logs = [p.read_text(errors='replace') for p in paths if p.is_file()]
    combined = '\n'.join(logs)
    model_loaded = any(MODEL in line and ('Params:' in line or 'Loading defender' in line) for line in combined.splitlines())
    decisions = max((sum(bool(re.search(r'MMAI action=\d+\s+\(confidence=', line)) for line in log.splitlines()) for log in logs), default=0)
    fallback = [line for line in combined.splitlines() if re.search(r'falling back to|fall back to BattleAI|fallback to BattleAI|MMAI: load error', line, re.I)]
    return {'model_load_logged': model_loaded, 'model_decisions_logged': decisions,
            'fallback_logged': bool(fallback), 'fallback_examples': fallback[:8]}


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--root', type=Path, default=Path.home() / 'Projects/VCMI-NeuralAI')
    p.add_argument('--case', default='B9')
    p.add_argument('--bin-dir', type=Path, help='Private trainer binary tree with compatible ONNX Runtime')
    a = p.parse_args()
    root = a.root.resolve()
    trainer_dir = root / 'trainer021'
    model = root / 'models/G002' / MODEL
    binary_dir = a.bin_dir.resolve() if a.bin_dir else trainer_dir / 'bin'
    require((binary_dir / 'vcmiclient').is_file() and (binary_dir / 'libvcmi.so').is_file(), 'trainer binaries missing')
    spec = importlib.util.spec_from_file_location('trainer021_original', trainer_dir / 'trainer.py')
    trainer = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(trainer_dir))
    spec.loader.exec_module(trainer)
    require(a.case in trainer.REF, 'unknown saved battle')
    trainer.check(trainer_dir / 'cases' / a.case)
    run = root / 'g002-game' / trainer.stamp()
    run.mkdir(parents=True, mode=0o700)
    print('G002_GAME_SESSION', run, flush=True)
    profile = run / 'profile'
    config, target = stage_profile(trainer.PROFILE, profile, model)
    trainer.PROFILE = profile
    attempt = run / 'battle'
    print('EXPERIMENTAL: human attacker, G002 defender (attacker-trained model)', flush=True)
    print('G002_PROFILE_READY', config, flush=True)
    report = {'generation': 'G002C1', 'case': a.case, 'model_sha256': MODEL_SHA, 'human_side': 'attacker',
              'model_side': 'defender', 'trained_side': 'attacker', 'experimental': True,
              'status': 'STARTING', 'binary_dir': str(binary_dir)}
    try:
        proc = trainer.start(a.case, 'MMAI', attempt, cases=trainer_dir / 'cases', b=binary_dir)
        print('GAME_STARTED', proc.pid, 'log:', attempt / 'console.log', flush=True)
        seen_model = seen_fallback = False
        while proc.poll() is None:
            evidence = observe(attempt)
            if evidence['model_load_logged'] and evidence['model_decisions_logged'] and not seen_model:
                print('G002_NATIVE_DECISION_OBSERVED', flush=True)
                seen_model = True
            if evidence['fallback_logged'] and not seen_fallback:
                print('WARNING: fallback reported; this is not a pure G002 battle.', flush=True)
                seen_fallback = True
            time.sleep(2)
        report.update(observe(attempt), exit_code=proc.returncode)
        actions = (attempt / 'actions.txt').read_text(errors='replace').splitlines() if (attempt / 'actions.txt').is_file() else []
        packet = attempt / (a.case + '.packet')
        result = attempt / (a.case + '.result')
        report.update(human_prompt_seen=any(s.startswith('PROMPT ') for s in actions),
                      auto_used='AUTO' in actions, result_present=result.is_file(),
                      initial_packet_equal=packet.is_file() and sha(packet) == trainer.REF[a.case]['hashes']['start.packet'],
                      model_unchanged=sha(model) == sha(target) == MODEL_SHA)
        if report['exit_code'] == 0 and report['model_load_logged'] and report['model_decisions_logged'] and not report['fallback_logged'] and report['human_prompt_seen'] and not report['auto_used'] and report['result_present'] and report['initial_packet_equal'] and report['model_unchanged']:
            report['status'] = 'EXPERIMENTAL_GAME_COMPLETE'
        else:
            report['status'] = 'UNVERIFIED_OR_INCOMPLETE'
    except Exception as exc:
        report.update(status='FAILED', error=str(exc))
        raise
    finally:
        dump(run / 'report.json', report)
        print('G002_GAME_RESULT', json.dumps(report, ensure_ascii=False), flush=True)
        print('REPORT', run / 'report.json', flush=True)
        try:
            pack_session(run, root / 'g002-archives')
        except Exception as exc:
            print('G002_ARCHIVE_FAILED', str(exc), file=sys.stderr, flush=True)
            if report['status'] != 'FAILED':
                raise
    return 0 if report['status'] == 'EXPERIMENTAL_GAME_COMPLETE' else 1


if __name__ == '__main__':
    raise SystemExit(main())
