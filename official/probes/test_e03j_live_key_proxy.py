"""Real HTTP positive and failure controls; no model or generated tool execution."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import copy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

from e03j_live_key_proxy import LiveKeyProxy
from test_e03_live_key_proxy import BODY, GRAMMAR, response


class FixtureDecoder:
    def tokenize(self, prompt):
        return [2, 7]

    def decode(self, tokens):
        return "<bos>credentials: '  xxx'", "<bos>credentials:' xxx'"


class Fixture:
    def __init__(self):
        self.render = {'prompt': "credentials: '  xxx'", 'e03_native_params': {
            'grammar': GRAMMAR, 'grammar_type': 'tool_calls'}}
        self.tokens = [2, 7]
        self.raw = None
        self.mutation = None
        self.posted = []
        self.model_calls = 0
        self.expected = []


@contextmanager
def transport_fixture(directory, decoder, enabled=True):
    fixture = Fixture()
    class Upstream(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            fixture.posted.append((self.path, body))
            if self.path == '/apply-template':
                data = fixture.render
            elif self.path == '/tokenize':
                data = {'tokens': fixture.tokens}
            else:
                fixture.model_calls += 1
                if fixture.raw is not None:
                    raw = fixture.raw
                    data = None
                else:
                    data = response('{"filepath":"a.py"}')
                    data['__verbose'] = {'prompt': "<bos>credentials:' xxx'", 'tokens_evaluated': 2,
                        'generation_settings': {'grammar': body.get('e03_tool_grammar_override', GRAMMAR)},
                        'stop_type': 'eos', 'tokens_predicted': 10}
                    if fixture.mutation:
                        fixture.mutation(data)
            if data is not None:
                raw = json.dumps(data, indent=1).encode()
            if self.path == '/v1/chat/completions':
                fixture.expected.append(raw)
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(raw)

    upstream = ThreadingHTTPServer(('127.0.0.1', 0), Upstream)
    worker = threading.Thread(target=upstream.serve_forever, daemon=True)
    worker.start()
    proxy = LiveKeyProxy('127.0.0.1', 0, '127.0.0.1', upstream.server_address[1],
        'fixture-secret', directory / 'capture', enabled=enabled,
        decoder=decoder, stop_path=directory / 'fatal-contract.json')
    proxy.start()
    try:
        yield fixture, proxy
    finally:
        proxy.close()
        upstream.shutdown()
        upstream.server_close()
        worker.join(timeout=3)


def send(proxy, body=BODY, token='fixture-secret'):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    request = urllib.request.Request(f'http://127.0.0.1:{proxy.port}/v1/chat/completions',
        data=json.dumps(body).encode(), headers={'Authorization': 'Bearer ' + token})
    try:
        with opener.open(request, timeout=10) as result:
            return result.status, result.read()
    except urllib.error.HTTPError as error:
        return error.code, error.read()


class LiveGateTests(unittest.TestCase):
    def test_apostrophe_display_and_response_bytes_qualify(self):
        with tempfile.TemporaryDirectory() as temp, transport_fixture(Path(temp), FixtureDecoder()) as (fixture, proxy):
            status, payload = send(proxy)
            self.assertEqual(status, 200)
            self.assertEqual(payload, fixture.expected[0])
            self.assertTrue(all(proxy.records[0]['prefix_grammar_gate'].values()))
            self.assertFalse(proxy.fatal.is_set())
            self.assertFalse(proxy.stop_path.exists())
            self.assertEqual(fixture.posted[-1][1]['messages'], BODY['messages'])
            self.assertEqual(fixture.posted[-1][1]['tools'], BODY['tools'])

    def test_prefix_count_and_grammar_errors_latch_concurrent_retries(self):
        for field, wrong in (('prompt', '<bos>same-sized-wrong'), ('tokens_evaluated', 3),
                             ('generation_settings', {'grammar': 'wrong'})):
            with self.subTest(field=field), tempfile.TemporaryDirectory() as temp:
                with transport_fixture(Path(temp), FixtureDecoder()) as (fixture, proxy):
                    fixture.mutation = lambda data: data['__verbose'].update({field: wrong})
                    with ThreadPoolExecutor(max_workers=5) as pool:
                        statuses = [row[0] for row in pool.map(lambda _: send(proxy), range(5))]
                    self.assertEqual(sorted(statuses), [502, 503, 503, 503, 503])
                    self.assertEqual(fixture.model_calls, 1)
                    self.assertEqual(proxy.blocked_requests, 4)
                    self.assertTrue(proxy.fatal.is_set())
                    stop = json.loads(proxy.stop_path.read_text())
                    self.assertEqual(stop['phase'], 'response-gate')
                    self.assertEqual(send(proxy)[0], 503)
                    self.assertEqual(fixture.model_calls, 1)
                    for path in Path(temp).rglob('*'):
                        if path.is_file():
                            self.assertNotIn(b'fixture-secret', path.read_bytes())

    def test_bad_input_ids_stop_before_generation(self):
        with tempfile.TemporaryDirectory() as temp, transport_fixture(Path(temp), FixtureDecoder()) as (fixture, proxy):
            fixture.tokens = [2, 8]
            self.assertEqual(send(proxy)[0], 502)
            self.assertEqual(send(proxy)[0], 503)
            self.assertEqual(fixture.model_calls, 0)
            self.assertEqual(proxy.fatal_record['phase'], 'prefix')

    def test_wrong_auth_does_not_trip_experiment(self):
        with tempfile.TemporaryDirectory() as temp, transport_fixture(Path(temp), FixtureDecoder()) as (fixture, proxy):
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            request = urllib.request.Request(f'http://127.0.0.1:{proxy.port}/v1/models',
                headers={'Authorization': 'Bearer wrong'})
            with self.assertRaises(urllib.error.HTTPError) as error:
                opener.open(request, timeout=3)
            self.assertEqual(error.exception.code, 401)
            self.assertFalse(proxy.fatal.is_set())
            self.assertEqual(fixture.posted, [])
            self.assertEqual(send(proxy)[0], 200)

    def test_argument_quality_error_is_forwarded_without_repair(self):
        with tempfile.TemporaryDirectory() as temp, transport_fixture(Path(temp), FixtureDecoder()) as (fixture, proxy):
            fixture.mutation = lambda data: data['choices'][0]['message']['tool_calls'][0]['function'].update(arguments='{}')
            status, payload = send(proxy)
            self.assertEqual(status, 200)
            self.assertEqual(payload, fixture.expected[0])
            self.assertFalse(proxy.records[0]['arguments']['clean'])
            self.assertFalse(proxy.fatal.is_set())


if __name__ == '__main__':
    unittest.main()
