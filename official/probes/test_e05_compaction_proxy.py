"""HTTP fixtures for E05 compaction-summary transport; no model inference."""

from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

from e05_compaction_proxy import CompactionProxy


class FixtureDecoder:
    def tokenize(self, prompt):
        return [2, 9]

    def decode(self, tokens):
        return '<bos>Summarize old events.', '<bos>Summarize old events.'


@contextmanager
def transport_fixture(directory, mutate=None):
    state = {'calls': 0, 'posted': [], 'expected': None}

    class Upstream(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            state['posted'].append((self.path, body))
            if self.path == '/apply-template':
                data = {'prompt': 'Summarize old events.',
                        'e03_native_params': {'grammar': '', 'grammar_type': 'none'}}
            elif self.path == '/tokenize':
                data = {'tokens': [2, 9]}
            else:
                state['calls'] += 1
                data = {'choices': [{'message': {'role': 'assistant', 'content': 'Compact summary.'}}],
                    'usage': {'prompt_tokens': 2, 'completion_tokens': 3, 'total_tokens': 5},
                    '__verbose': {'prompt': '<bos>Summarize old events.', 'tokens_evaluated': 2,
                        'generation_settings': {'grammar': ''}, 'stop_type': 'eos',
                        'tokens_predicted': 3}}
                if mutate:
                    mutate(data)
            raw = json.dumps(data).encode()
            if self.path == '/v1/chat/completions':
                state['expected'] = raw
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(raw)

    upstream = ThreadingHTTPServer(('127.0.0.1', 0), Upstream)
    worker = threading.Thread(target=upstream.serve_forever, daemon=True)
    worker.start()
    proxy = CompactionProxy('127.0.0.1', 0, '127.0.0.1', upstream.server_address[1],
        'fixture-secret', directory / 'capture', enabled=False, decoder=FixtureDecoder(),
        stop_path=directory / 'fatal-contract.json')
    proxy.start()
    try:
        yield state, proxy
    finally:
        proxy.close()
        upstream.shutdown()
        upstream.server_close()
        worker.join(timeout=3)


def send(proxy):
    body = {'model': 'fixture', 'messages': [{'role': 'user', 'content': 'Summarize old events.'}]}
    request = urllib.request.Request(f'http://127.0.0.1:{proxy.port}/v1/chat/completions',
        data=json.dumps(body).encode(), headers={'Authorization': 'Bearer fixture-secret',
                                                'Content-Type': 'application/json'})
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(request, timeout=10) as result:
            return result.status, result.read()
    except urllib.error.HTTPError as error:
        return error.code, error.read()


class CompactionProxyTests(unittest.TestCase):
    def test_summary_is_forwarded_byte_exact_and_classified(self):
        with tempfile.TemporaryDirectory() as temp, transport_fixture(Path(temp)) as (state, proxy):
            status, payload = send(proxy)
            self.assertEqual(status, 200)
            self.assertEqual(payload, state['expected'])
            self.assertEqual(state['calls'], 1)
            self.assertEqual(proxy.records[0]['request_kind'], 'compaction-summary')
            self.assertTrue(all(proxy.records[0]['prefix_grammar_gate'].values()))
            self.assertFalse(proxy.fatal.is_set())
            self.assertTrue(state['posted'][-1][1]['verbose'])
            self.assertNotIn('tools', state['posted'][-1][1])

    def test_summary_prefix_fault_latches(self):
        def mutate(data):
            data['__verbose']['tokens_evaluated'] = 3
        with tempfile.TemporaryDirectory() as temp, transport_fixture(Path(temp), mutate) as (state, proxy):
            self.assertEqual(send(proxy)[0], 502)
            self.assertEqual(send(proxy)[0], 503)
            self.assertEqual(state['calls'], 1)
            self.assertTrue(proxy.fatal.is_set())


if __name__ == '__main__':
    unittest.main()
