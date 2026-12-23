#!/usr/bin/env python3
"""Step 7: what THIS llama.cpp build supports, and 1/2/4 concurrent requests.

Start the server yourself, then point --url at it. Several --url values measure separate processes.
"""
import argparse
import json
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import qwen as Q

FLAGS = ('--reasoning-budget', '--reasoning-effort', '--reasoning ', '--parallel', '--kv-unified', '--cont-batching',
         '--no-repack', '--spec-type', '--json-schema', '--load-mode', '--metrics', '--threads-batch')
SCHEMA = {'type': 'object', 'additionalProperties': False, 'required': ['id'],
          'properties': {'id': {'type': 'integer', 'enum': [1, 2, 3]}}}


def flags(binary):
    r = subprocess.run([binary, '--help'], capture_output=True, text=True, timeout=60)
    text = r.stdout + r.stderr
    v = subprocess.run([binary, '--version'], capture_output=True, text=True, timeout=60)
    return {'version': (v.stdout + v.stderr).strip()[:300], 'help_flags': {f.strip(): f in text for f in FLAGS}}


def question(budget, extra=None, salt='', filler=0):
    board = ' '.join(f'stack{i} hp {i * 7 % 101}' for i in range(filler))
    body = Q.payload('Answer with JSON.', {'salt': salt, 'board': board, 'task': 'Three options: 1, 2, 3. '
                     'A dragon guards option 2. Which id is safest and why is that hard?'}, SCHEMA, budget, 256)
    body['cache_prompt'] = False
    body.update(extra or {})
    return body


def probes(url):
    """Behaviour, not documentation: each feature is exercised and the reply inspected."""
    out = {}
    cases = {'thinking_off': question(0), 'budget_32': question(32), 'budget_512': question(512),
             'effort_low': question(2048, {'reasoning_effort': 'low'})}
    for name, body in cases.items():
        answer, r = Q.ask(body, url)
        out[name] = {'valid_json': answer is not None, 'reasoning_chars': r.get('reasoning_chars'),
                     'completion_tokens': r.get('usage', {}).get('completion_tokens'),
                     'seconds': round(r['seconds'], 1), 'error': r.get('error')}
    a, b, off = out['budget_32']['reasoning_chars'], out['budget_512']['reasoning_chars'], out['thinking_off']
    out['conclusion'] = {
        'thinking_can_be_disabled': off['valid_json'] and off['reasoning_chars'] == 0,
        'per_request_budget_works': a is not None and b is not None and 0 < a < 250 and b > a,
        'json_schema_with_thinking': out['budget_512']['valid_json']}
    return out


def memory_mb(pid):
    text = Path(f'/proc/{pid}/smaps_rollup').read_text()
    values = dict(line.split(':', 1) for line in text.splitlines()[1:])
    return {k: int(values[k].split()[0]) // 1024 for k in ('Rss', 'Pss', 'Anonymous') if k in values}


def load_test(urls, pids, concurrency, tokens, filler):
    def one(i):
        body = question(0, {'ignore_eos': True, 'max_tokens': tokens}, salt=f'{time.time_ns()}-{i}', filler=filler)
        del body['response_format']
        return Q.ask(body, urls[i % len(urls)])[1]

    cpu = [Q.cpu_seconds(p) for p in pids]
    t = time.monotonic()
    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        records = list(pool.map(one, range(concurrency)))
    wall = time.monotonic() - t
    errors = [r['error'] for r in records if 'error' in r]
    if errors:
        return {'concurrency': concurrency, 'error': errors[0]}
    generated = sum(r['usage'].get('completion_tokens', 0) for r in records)
    return {'concurrency': concurrency, 'wall_seconds': round(wall, 1), 'generated_tokens': generated,
            'prompt_tokens_each': records[0]['usage'].get('prompt_tokens'),
            'aggregate_tokens_per_second': round(generated / wall, 2),
            'per_request_tokens_per_second': [round(r['timings'].get('predicted_per_second', 0), 2) for r in records],
            'server_cpu_seconds': round(sum(Q.cpu_seconds(p) - c for p, c in zip(pids, cpu)), 1) if pids else None,
            'server_memory_mb': [memory_mb(p) for p in pids]}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--url', action='append', help='default ' + Q.URL)
    p.add_argument('--server-pid', type=int, action='append', default=[])
    p.add_argument('--binary', help='path of the installed llama-server')
    p.add_argument('--label', required=True, help='e.g. one-server-np4 or four-servers')
    p.add_argument('--tokens', type=int, default=256)
    p.add_argument('--filler', type=int, default=1500, help='prompt size control, about 5 tokens each')
    p.add_argument('--out', type=Path, default=Path('.'))
    a = p.parse_args()
    urls = a.url or [Q.URL]
    report = {'label': a.label, 'urls': len(urls)}
    if a.binary:
        report['build'] = flags(a.binary)
    props = Q.http(urls[0] + '/props', timeout=30)
    report['props'] = {k: props.get(k) for k in ('total_slots', 'build_info', 'model_alias')}
    report['props']['n_ctx_per_slot'] = props.get('default_generation_settings', {}).get('n_ctx')
    report['probes'] = probes(urls[0])
    print(json.dumps(report['probes']['conclusion']), flush=True)
    report['load'] = []
    for n in (1, 2, 4):
        report['load'].append(load_test(urls, a.server_pid, n, a.tokens, a.filler))
        print('BENCH', json.dumps(report['load'][-1]), flush=True)
    a.out.mkdir(parents=True, exist_ok=True)
    path = a.out / f'bench-{a.label}.json'
    path.write_text(json.dumps(report, indent=2) + '\n')
    print('REPORT', path)


if __name__ == '__main__':
    main()
