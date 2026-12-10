"""Concurrent logging proxy between the harness and llama-server (M2).

Same request cleaning and thought splitting as 20261022-1417-activation-screen/strict_proxy.py (local backend), but
WITHOUT its global lock: concurrent ParallelAgent branches must reach the server concurrently. One upstream attempt
per request, no retries. Each row records start/end time and which branch sent it (from the system prompt).
"""
import copy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import threading
import time
import urllib.request

ALIAS = 'gemma-4-31b-it-qat-w4a16-ct'
KEEP = {'messages', 'tools', 'tool_choice', 'temperature', 'top_p', 'max_tokens', 'stop', 'n'}


def clean_request(body):
    result = {k: copy.deepcopy(v) for k, v in body.items() if k in KEEP}
    result['model'] = ALIAS
    result['max_tokens'] = min(int(body.get('max_tokens', body.get('max_completion_tokens', 8192))), 8192)
    result['stream'] = False
    return result


def split_thoughts(response):
    response = copy.deepcopy(response)
    for choice in response.get('choices', []):
        msg = choice.get('message') or {}
        if msg.get('reasoning') and not msg.get('reasoning_content'):
            msg['reasoning_content'] = msg.pop('reasoning')
        content = msg.get('content')
        if isinstance(content, str):
            thoughts = []
            for tag in ['think', 'thought']:
                pat = re.compile('<' + tag + r'>(.*?)</' + tag + '>', re.S)
                thoughts.extend(pat.findall(content)); content = pat.sub('', content)
            if thoughts:
                msg['content'] = content.strip() or None
                msg['reasoning_content'] = '\n'.join(thoughts)
    return response


def branch_of(request):
    system = ''
    for m in request.get('messages', []):
        if m.get('role') == 'system':
            system = m['content'] if isinstance(m['content'], str) else json.dumps(m['content'])
            break
    if 'second engineer on the issue' in system:
        return 'second'
    if 'PARALLEL COLLEAGUE' in system or 'TEST-ONLY PRIMARY' in system:
        return 'primary'
    if 'summar' in system.lower() or not system:
        return 'other'  # e.g. the compaction summariser
    return 'unknown'


class Proxy:
    def __init__(self, upstream, key, out):
        self.upstream, self.key = upstream, key
        self.out = Path(out); self.out.mkdir(parents=True, exist_ok=True)
        self.lock = threading.Lock(); self.rows = []; self.inflight = 0; self.max_inflight = 0
        parent = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def reply(self, status, obj):
                data = json.dumps(obj).encode()
                self.send_response(status); self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(data))); self.end_headers()
                try:
                    self.wfile.write(data)
                except (BrokenPipeError, ConnectionResetError):
                    pass

            def do_GET(self):
                self.reply(200, {'object': 'list', 'data': [{'id': ALIAS, 'object': 'model'}]})

            def do_POST(self):
                row = {'start': time.time()}
                with parent.lock:
                    parent.inflight += 1
                    parent.max_inflight = max(parent.max_inflight, parent.inflight)
                    row['inflight_at_start'] = parent.inflight
                try:
                    body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                    request = clean_request(body)
                    row.update(branch=branch_of(request), n_messages=len(request.get('messages', [])),
                               prompt_chars=len(json.dumps(request.get('messages', []))))
                    req = urllib.request.Request(parent.upstream, data=json.dumps(request).encode(),
                                                 headers={'Content-Type': 'application/json',
                                                          'Authorization': 'Bearer ' + parent.key})
                    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
                    with opener.open(req, timeout=300) as resp:
                        raw = json.loads(resp.read())
                    usage = raw.get('usage') or {}
                    msg = (raw.get('choices') or [{}])[0].get('message') or {}
                    row.update(status=200, prompt_tokens=usage.get('prompt_tokens'),
                               completion_tokens=usage.get('completion_tokens'),
                               tool_calls=[(tc.get('function') or {}).get('name') for tc in msg.get('tool_calls') or []])
                    self.reply(200, split_thoughts(raw))
                except Exception as exc:
                    row.update(status=502, error=f'{type(exc).__name__}: {exc}'[:400])
                    self.reply(502, {'error': {'message': row['error'], 'type': 'UpstreamError'}})
                finally:
                    row['end'] = time.time()
                    with parent.lock:
                        parent.inflight -= 1
                        parent.rows.append(row)
                        with (parent.out / 'calls.jsonl').open('a', encoding='utf-8') as f:
                            f.write(json.dumps(row) + '\n')

        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def start(self):
        self.thread.start()
        return f'http://127.0.0.1:{self.server.server_port}/v1'

    def close(self):
        self.server.shutdown(); self.server.server_close(); self.thread.join(timeout=5)


def overlap_seconds(rows, a='primary', b='second'):
    """Seconds during which both branches had a request in flight."""
    events = []
    for r in rows:
        if r.get('branch') in (a, b):
            events += [(r['start'], 1, r['branch']), (r['end'], -1, r['branch'])]
    events.sort()
    live = {a: 0, b: 0}; total = 0.0; prev = None
    for t, d, br in events:
        if prev is not None and live[a] > 0 and live[b] > 0:
            total += t - prev
        live[br] += d; prev = t
    return round(total, 2)
