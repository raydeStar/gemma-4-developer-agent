"""E03j private adapter: actual forward decoding and latched admission failure."""

import hashlib
import http.client
import json
import secrets
import threading
import time

from http_capture_proxy import CaptureProxy
from e03_live_key_proxy import instrument_request, apply_live_grammar, audit_arguments
from e03j_forward_decoder import prepare_prefix, response_gate


class LiveKeyProxy(CaptureProxy):
    def __init__(self, *args, enabled, decoder, stop_path):
        super().__init__(*args)
        self.enabled, self.decoder, self.stop_path = enabled, decoder, stop_path
        self.admission = threading.Lock()
        self.fatal = threading.Event()
        self.closing = threading.Event()
        self.fatal_record = None
        self.blocked_requests = 0

    def close(self):
        self.closing.set()
        super().close()
        with self.admission:
            pass  # Let the current writer release the decoder before closing it.

    def trip(self, record):
        if self.fatal.is_set():
            return
        self.fatal_record = {key: record[key] for key in
            ('sequence', 'phase', 'error_type', 'prefix_grammar_gate') if key in record}
        self.fatal.set()
        temporary = self.stop_path.with_suffix('.tmp')
        temporary.write_text(json.dumps(self.fatal_record), encoding='utf-8')
        temporary.replace(self.stop_path)

    def upstream_json(self, route, body):
        connection = http.client.HTTPConnection(self.upstream_host, self.upstream_port, timeout=30)
        try:
            connection.request('POST', route, body=json.dumps(body).encode(), headers={
                'Authorization': 'Bearer ' + self.token, 'Content-Type': 'application/json'})
            response = connection.getresponse()
            payload = response.read(8 * 1024 * 1024 + 1)
            if response.status != 200 or len(payload) > 8 * 1024 * 1024:
                raise ValueError('Template/tokenizer gate failed')
            return json.loads(payload)
        finally:
            connection.close()

    def forward(self, handler):
        authorization = handler.headers.get('Authorization', '')
        if not secrets.compare_digest(authorization, 'Bearer ' + self.token):
            handler.send_error(401, 'Private experiment endpoint')
            return
        if (handler.command, handler.path) not in (
                ('GET', '/v1/models'), ('POST', '/v1/chat/completions')):
            handler.send_error(404, 'Route/method not qualified')
            return
        if handler.headers.get('Transfer-Encoding'):
            handler.send_error(411, 'Content-Length required')
            return
        try:
            length = int(handler.headers.get('Content-Length', '0'))
        except ValueError:
            handler.send_error(400, 'Invalid length')
            return
        if not 0 <= length <= 8 * 1024 * 1024:
            handler.send_error(413, 'Request budget exceeded')
            return
        incoming = handler.rfile.read(length)
        if len(incoming) != length:
            handler.send_error(400, 'Incomplete request')
            return
        # Single admission lock covers generation AND verdict: queued retries wait.
        with self.admission:
            if self.fatal.is_set() or self.stop_path.exists() or self.closing.is_set():
                self.blocked_requests += 1
                handler.send_error(503, 'Experiment stopped after a contract failure')
                return
            self._forward_admitted(handler, authorization, incoming)

    def _forward_admitted(self, handler, authorization, incoming):
        self.sequence += 1
        label = f'{self.sequence:04d}'
        record = {'sequence': self.sequence, 'method': handler.command, 'path': handler.path,
            'request_sha256': hashlib.sha256(incoming).hexdigest(), 'complete': False,
            'constraint_enabled': self.enabled, 'request_transformed': False,
            'generation_forwarded': False, 'phase': 'capture'}
        started = time.monotonic()
        connection = http.client.HTTPConnection(self.upstream_host, self.upstream_port, timeout=180)
        sent_headers = False
        try:
            (self.output / f'{label}-incoming.body').write_bytes(incoming)
            outgoing = incoming
            if handler.path == '/v1/chat/completions':
                record['phase'] = 'prefix'
                body = instrument_request(json.loads(incoming))
                rendered = self.upstream_json('/apply-template', {**body, 'e03_return_params': True})
                params = rendered['e03_native_params']
                tokens = self.upstream_json('/tokenize', {'content': rendered['prompt'],
                    'add_special': True, 'parse_special': True})['tokens']
                prefix = prepare_prefix(self.decoder, rendered['prompt'], tokens)
                forwarded, effective = apply_live_grammar(body, params, self.enabled)
                outgoing = json.dumps(forwarded).encode()
                for suffix, value in (('render', rendered), ('prompt-tokens', tokens), ('forward-prefix', prefix)):
                    (self.output / f'{label}-{suffix}.json').write_text(json.dumps(value), encoding='utf-8')
                record.update(request_transformed=True, expected_prompt_tokens=len(tokens),
                    tool_schema_sha256=hashlib.sha256(json.dumps(body['tools'], sort_keys=True).encode()).hexdigest(),
                    effective_grammar_sha256=hashlib.sha256(effective.encode()).hexdigest())
            (self.output / f'{label}-request.body').write_bytes(outgoing)
            record['outgoing_sha256'] = hashlib.sha256(outgoing).hexdigest()
            record['phase'] = 'upstream'
            record['generation_forwarded'] = handler.path == '/v1/chat/completions'
            connection.request(handler.command, handler.path, body=outgoing, headers={
                'Authorization': authorization, 'Content-Type': 'application/json'})
            response = connection.getresponse()
            raw_bytes = response.read(32 * 1024 * 1024 + 1)
            if len(raw_bytes) > 32 * 1024 * 1024:
                raise ValueError('Response budget exceeded')
            (self.output / f'{label}-response.body').write_bytes(raw_bytes)
            record.update(status=response.status, response_bytes=len(raw_bytes),
                response_sha256=hashlib.sha256(raw_bytes).hexdigest())
            if response.status != 200:
                raise ValueError('Upstream HTTP failure')
            if handler.path == '/v1/chat/completions':
                record['phase'] = 'response-gate'
                full = json.loads(raw_bytes)
                raw = full['__verbose']
                parity = response_gate(prefix, raw, effective)
                record.update(prefix_grammar_gate=parity, arguments=audit_arguments(full, body),
                    usage=full.get('usage'), stop_type=raw['stop_type'], tokens_predicted=raw['tokens_predicted'])
                if not all(parity.values()):
                    raise ValueError('Actual prefix/effective grammar gate failed')
            record['phase'] = 'forward-response'
            handler.send_response(response.status)
            handler.send_header('Content-Type', response.getheader('Content-Type', 'application/json'))
            handler.send_header('Connection', 'close')
            handler.end_headers()
            sent_headers = True
            handler.wfile.write(raw_bytes)
            handler.wfile.flush()
            record['complete'] = True
        except Exception as error:
            record.update(error_type=type(error).__name__, contract_error=True)
            try:
                self.trip(record)
            except OSError:
                record['stop_signal_write_failed'] = True
            if not sent_headers:
                handler.send_error(502, 'Live grammar adapter contract failed')
        finally:
            connection.close()
            handler.close_connection = True
            record['elapsed_seconds'] = time.monotonic() - started
            with self.lock:
                self.records.append(record)
            (self.output / f'{label}-meta.json').write_text(json.dumps(record, indent=2), encoding='utf-8')
