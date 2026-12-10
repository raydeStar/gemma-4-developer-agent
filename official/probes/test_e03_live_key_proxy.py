"""CPU live-boundary tests; no neural inference and no generated tools executed."""

import copy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
import urllib.request

from e03_live_key_proxy import instrument_request, apply_live_grammar, audit_arguments, LiveKeyProxy

GRAMMAR = 'tool-read-file ::= ("read_file") gemma4-dict\ngemma4-dict ::= "{}"\n'
BODY = {'model': 'fixture', 'messages': [{'role': 'user', 'content': 'keep\r\n'}],
    'tools': [{'type': 'function', 'function': {'name': 'read_file', 'parameters': {
        'type': 'object', 'properties': {'filepath': {'type': 'STRING'},
        'start_line': {'any_of': [{'type': 'INTEGER'}, {'type': 'NULL'}], 'nullable': True}},
        'required': ['filepath']}}}], 'max_tokens': 16384, 'temperature': .2}


def response(arguments):
    return {'choices': [{'message': {'tool_calls': [{'type': 'function', 'id': 'fixture',
        'function': {'name': 'read_file', 'arguments': arguments}}]}}]}


class BoundaryTests(unittest.TestCase):
    def test_history_schema_cap_and_input_are_preserved(self):
        before = copy.deepcopy(BODY)
        instrumented = instrument_request(BODY)
        baseline, original = apply_live_grammar(instrumented, {'grammar': GRAMMAR, 'grammar_type': 'tool_calls'}, False)
        candidate, effective = apply_live_grammar(instrumented, {'grammar': GRAMMAR, 'grammar_type': 'tool_calls'}, True)
        self.assertEqual(BODY, before)
        self.assertEqual(original, GRAMMAR)
        self.assertNotEqual(effective, original)
        self.assertEqual(candidate.pop('e03_tool_grammar_override'), effective)
        self.assertEqual(candidate, baseline)
        self.assertEqual(candidate['messages'], BODY['messages'])
        self.assertEqual(candidate['tools'], BODY['tools'])
        self.assertEqual(candidate['max_tokens'], 16384)

    def test_unqualified_requests_stop(self):
        for extra in ({'stream': True}, {'tool_choice': 'required'}, {'grammar': ''},
                      {'e03_tool_grammar_override': 'bad'}, {'e03_return_params': True}):
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                instrument_request({**BODY, **extra})
        with self.assertRaises(ValueError):
            apply_live_grammar(BODY, {'grammar': GRAMMAR}, True)

    def test_actual_schema_names_drive_constraint(self):
        renamed = copy.deepcopy(BODY)
        props = renamed['tools'][0]['function']['parameters']['properties']
        props['first_line'] = props.pop('start_line')
        _, effective = apply_live_grammar(renamed, {'grammar': GRAMMAR, 'grammar_type': 'tool_calls'}, True)
        self.assertIn('"first_line"', effective)
        self.assertNotIn('"start_line"', effective)

    def test_argument_contract_rejects_duplicates_extra_types_and_path_markers(self):
        self.assertTrue(audit_arguments(response('{"filepath":"a.py","start_line":3}'), BODY)['clean'])
        self.assertTrue(audit_arguments(response('{"filepath":"a.py","start_line":null}'), BODY)['clean'])
        for text in ('{bad', '{}', '[]', '{"filepath":"a.py","metadata":3}',
                     '{"filepath":"a.py","start_line":true}',
                     '{"filepath":"a.py","filepath":"b.py"}', '{"filepath":"a<|bad"}'):
            with self.subTest(text=text):
                self.assertFalse(audit_arguments(response(text), BODY)['clean'])
        self.assertTrue(audit_arguments({'choices': [{'message': {'content': 'done'}}]}, BODY)['clean'])


class TransportTests(unittest.TestCase):
    def test_real_http_capture_preserves_response_and_suppresses_auth(self):
        owner = self
        posted = []
        expected = []
        class Upstream(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                posted.append((self.path, body))
                if self.path == '/apply-template':
                    data = {'prompt': 'short', 'e03_native_params': {'grammar': GRAMMAR, 'grammar_type': 'tool_calls'}}
                elif self.path == '/tokenize':
                    data = {'tokens': [1, 2]}
                else:
                    data = response('{"filepath":"a.py"}')
                    data['__verbose'] = {'prompt': '<bos>short', 'tokens_evaluated': 2,
                        'generation_settings': {'grammar': body['e03_tool_grammar_override']},
                        'stop_type': 'eos', 'tokens_predicted': 10}
                raw = json.dumps(data, indent=1).encode()
                if self.path == '/v1/chat/completions':
                    expected.append(raw)
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.end_headers()
                self.wfile.write(raw)
        upstream = ThreadingHTTPServer(('127.0.0.1', 0), Upstream)
        worker = threading.Thread(target=upstream.serve_forever, daemon=True)
        worker.start()
        try:
            with tempfile.TemporaryDirectory() as temp:
                directory = Path(temp) / 'capture'
                proxy = LiveKeyProxy('127.0.0.1', 0, '127.0.0.1', upstream.server_address[1],
                                     'fixture-secret-never-log', directory, enabled=True)
                proxy.start()
                try:
                    incoming = json.dumps(BODY).encode()
                    request = urllib.request.Request(f'http://127.0.0.1:{proxy.port}/v1/chat/completions',
                        data=incoming, headers={'Authorization': 'Bearer fixture-secret-never-log'})
                    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
                    with opener.open(request, timeout=3) as result:
                        actual = result.read()
                    self.assertEqual(actual, expected[0])
                    for _ in range(50):
                        if proxy.records:
                            break
                        time.sleep(.01)
                    self.assertTrue(proxy.records[0]['complete'])
                    self.assertTrue(proxy.records[0]['arguments']['clean'])
                    self.assertEqual((directory / '0001-incoming.body').read_bytes(), incoming)
                    self.assertEqual((directory / '0001-response.body').read_bytes(), actual)
                    self.assertEqual([item[0] for item in posted], ['/apply-template', '/tokenize', '/v1/chat/completions'])
                    self.assertEqual(posted[-1][1]['messages'], BODY['messages'])
                    for path in directory.iterdir():
                        self.assertNotIn(b'fixture-secret-never-log', path.read_bytes())
                finally:
                    proxy.close()
        finally:
            upstream.shutdown()
            upstream.server_close()
            worker.join(timeout=3)


if __name__ == '__main__':
    unittest.main()
