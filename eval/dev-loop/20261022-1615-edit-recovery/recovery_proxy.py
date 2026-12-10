"""Script two real setup calls, then permit eight no-retry local model requests."""
import copy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import threading
import time
import urllib.request
from strict_proxy import ALIAS, Gate, clean_request, split_thoughts
from common import save

SEED = [('read_file', {'filepath': 'notes.py'}),
        ('edit_file', {'filepath': 'notes.py', 'old_string': '    return decorate(text)', 'new_string': '    return text'})]
SUMMARY = {'status': 'ok', 'summary': 'Read notes.py: it defines a prefix, render_note(text), and label(). Exact source omitted by the synthetic context-loss intervention. No edit has succeeded.'}


def scripted_response(number):
    name, args = SEED[number - 1]
    return {'id': 'seed-' + str(number), 'object': 'chat.completion', 'created': int(time.time()), 'model': ALIAS,
            'choices': [{'index': 0, 'finish_reason': 'tool_calls', 'message': {'role': 'assistant', 'content': None,
                        'tool_calls': [{'id': 'seed-' + str(number), 'type': 'function', 'function': {'name': name, 'arguments': json.dumps(args)}}]}}],
            'usage': {'prompt_tokens': 0, 'completion_tokens': 0, 'total_tokens': 0}}


def intervene(request, arm):
    result = copy.deepcopy(request)
    matches = 0
    for message in result['messages']:
        if message.get('role') == 'tool' and message.get('tool_call_id') == 'seed-1':
            matches += 1
            if arm == 'summary':
                message['content'] = json.dumps(SUMMARY)
    assert matches == 1, 'Seed source observation missing or duplicated; cannot interpret context intervention'
    return result


class RecoveryProxy:
    def __init__(self, upstream, key, arm, out, deadline):
        self.upstream, self.key, self.arm, self.out = upstream, key, arm, out
        out.mkdir(parents=True, exist_ok=False)
        self.gate = Gate(0, 8, deadline, 'local')
        self.received = 0
        self.rows = []
        parent = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                parent.received += 1
                row = {'at': time.time(), 'attempts': 0, 'proxy_request': parent.received}
                status = 200
                try:
                    body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                    if parent.received <= 2:
                        response = scripted_response(parent.received)
                        row.update(injected_setup=True, request=body)
                    else:
                        request = intervene(clean_request(body, 'local'), parent.arm)
                        if parent.received == 3:
                            errors = [m for m in request['messages'] if m.get('role') == 'tool' and m.get('tool_call_id') == 'seed-2']
                            assert len(errors) == 1 and 'FileEditError' in errors[0]['content'], 'Seed rejection was not observed'
                        parent.gate.reserve(request)
                        row.update(attempts=1, request_number=parent.gate.calls, request=request, injected_setup=False)
                        req = urllib.request.Request(parent.upstream, data=json.dumps(request).encode(),
                            headers={'Content-Type': 'application/json', 'Authorization': 'Bearer ' + parent.key})
                        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
                        with opener.open(req, timeout=min(240, max(1, parent.gate.deadline - time.time()))) as resp:
                            response = json.load(resp)
                        assert isinstance(response.get('usage', {}).get('completion_tokens'), int), 'Missing local token accounting'
                    row.update(response=response, status=200, cost_usd=0)
                    response = split_thoughts(response)
                except Exception as exc:
                    parent.gate.failed = 'STOP_NO_RETRY'
                    status = 502
                    row.update(status=status, error_type=type(exc).__name__, error=str(exc))
                    response = {'error': {'message': str(exc), 'type': 'ExperimentStopped'}}
                finally:
                    row['seconds'] = time.time() - row['at']
                    parent.rows.append(row)
                    with (out / 'calls.jsonl').open('a', encoding='utf-8') as f:
                        f.write(json.dumps(row) + '\n')
                    (out / 'usage.json').write_text(json.dumps({'physical_calls': parent.gate.calls, 'injected_setup_calls': min(2, parent.received), 'failed': parent.gate.failed}))
                data = json.dumps(response).encode()
                self.send_response(status)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(data)))
                self.end_headers()
                try:
                    self.wfile.write(data)
                except (BrokenPipeError, ConnectionResetError):
                    pass

        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def start(self):
        self.thread.start()
        return f'http://127.0.0.1:{self.server.server_port}/v1'

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)
