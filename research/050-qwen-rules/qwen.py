"""One llama-server request with measured wall and server CPU time."""
import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path

URL = 'http://127.0.0.1:8091'
NO_PROXY = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def http(url, payload=None, timeout=None):
    data = None if payload is None else json.dumps(payload, ensure_ascii=False, allow_nan=False).encode()
    req = urllib.request.Request(url, data=data, headers={'Content-Type': 'application/json'})
    try:
        with NO_PROXY.open(req, timeout=timeout) as response:
            return json.loads(response.read())
    except urllib.error.HTTPError as e:
        raise OSError(f'HTTP {e.code}: {e.read()[:500]!r}') from e


def cpu_seconds(pid):
    """utime+stime of a process, or None without a pid."""
    if not pid:
        return None
    fields = Path(f'/proc/{pid}/stat').read_text().rsplit(')', 1)[1].split()
    return (int(fields[11]) + int(fields[12])) / os.sysconf('SC_CLK_TCK')


def payload(system, user, schema, budget, max_answer=1024):
    """budget=0: thinking off. budget>0: at most that many thinking tokens."""
    body = {'model': 'castle-qwen', 'stream': False,
            'messages': [{'role': 'system', 'content': system},
                         {'role': 'user', 'content': json.dumps(user, ensure_ascii=False, separators=(',', ':'))}],
            'response_format': {'type': 'json_schema', 'json_schema': {'name': 'answer', 'strict': True,
                                                                      'schema': schema}},
            'chat_template_kwargs': {'enable_thinking': budget > 0},
            'max_tokens': budget + max_answer}
    if budget > 0:
        body.update(thinking_budget_tokens=budget, temperature=1.0, top_p=.95, top_k=20)
    else:
        body.update(temperature=.7, top_p=.8, top_k=20)
    return body


def ask(body, url=URL, pid=None):
    """Returns (parsed JSON or None, record). A broken answer is a result, not a crash."""
    before = cpu_seconds(pid)
    t = time.monotonic()
    record = {}
    answer = None
    try:
        reply = http(url + '/v1/chat/completions', body)
        choice = reply['choices'][0]
        record = {'finish_reason': choice.get('finish_reason'), 'usage': reply.get('usage', {}),
                  'timings': reply.get('timings', {}),
                  'reasoning_chars': len(choice['message'].get('reasoning_content') or '')}
        record['content'] = choice['message'].get('content')
        if choice.get('finish_reason') == 'stop':
            answer = json.loads(record['content'])
    except OSError as e:  # server down or request refused: not an answer of the model
        record.update(error=repr(e), transport=True)
    except (ValueError, KeyError, IndexError, TypeError) as e:
        record['error'] = repr(e)
    record['seconds'] = time.monotonic() - t
    after = cpu_seconds(pid)
    record['cpu_seconds'] = None if after is None else after - before
    return answer, record
