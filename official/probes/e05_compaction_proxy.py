"""E05 capture path for ordinary tool calls plus ADK compaction summaries."""

import copy
import hashlib
import http.client
import json
import time

from e03j_forward_decoder import prepare_prefix, response_gate
from e03j_live_key_proxy import LiveKeyProxy


class CompactionProxy(LiveKeyProxy):
    """Keep the qualified agent path and add a no-tools summarizer path."""

    def _forward_admitted(self, handler, authorization, incoming):
        if handler.path == '/v1/chat/completions':
            try:
                body = json.loads(incoming)
            except (TypeError, ValueError):
                body = None
            if isinstance(body, dict) and not body.get('tools'):
                self._forward_summary(handler, authorization, incoming, body)
                return
        super()._forward_admitted(handler, authorization, incoming)

    def _forward_summary(self, handler, authorization, incoming, body):
        self.sequence += 1
        label = f'{self.sequence:04d}'
        record = {'sequence': self.sequence, 'method': handler.command, 'path': handler.path,
            'request_sha256': hashlib.sha256(incoming).hexdigest(), 'complete': False,
            'constraint_enabled': False, 'request_transformed': False,
            'generation_forwarded': False, 'request_kind': 'compaction-summary',
            'phase': 'capture'}
        started = time.monotonic()
        connection = http.client.HTTPConnection(self.upstream_host, self.upstream_port, timeout=180)
        sent_headers = False
        try:
            (self.output / f'{label}-incoming.body').write_bytes(incoming)
            if body.get('stream', False) or any(key in body for key in
                    ('grammar', 'e03_tool_grammar_override', 'e03_return_params', 'verbose', 'return_tokens')):
                raise ValueError('Compaction request shape is not qualified')
            forwarded = copy.deepcopy(body)
            forwarded.update(verbose=True, return_tokens=True)
            record['phase'] = 'prefix'
            rendered = self.upstream_json('/apply-template', {**forwarded, 'e03_return_params': True})
            tokens = self.upstream_json('/tokenize', {'content': rendered['prompt'],
                'add_special': True, 'parse_special': True})['tokens']
            prefix = prepare_prefix(self.decoder, rendered['prompt'], tokens)
            effective = rendered['e03_native_params'].get('grammar', '')
            outgoing = json.dumps(forwarded).encode()
            for suffix, value in (('render', rendered), ('prompt-tokens', tokens),
                                  ('forward-prefix', prefix)):
                (self.output / f'{label}-{suffix}.json').write_text(json.dumps(value), encoding='utf-8')
            (self.output / f'{label}-request.body').write_bytes(outgoing)
            record.update(request_transformed=True, expected_prompt_tokens=len(tokens),
                effective_grammar_sha256=hashlib.sha256(effective.encode()).hexdigest(),
                outgoing_sha256=hashlib.sha256(outgoing).hexdigest(), phase='upstream',
                generation_forwarded=True)
            connection.request('POST', handler.path, body=outgoing, headers={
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
            record['phase'] = 'response-gate'
            full = json.loads(raw_bytes)
            raw = full['__verbose']
            parity = response_gate(prefix, raw, effective)
            tool_calls = [call for choice in full.get('choices', [])
                          for call in (choice.get('message', {}).get('tool_calls') or [])]
            record.update(prefix_grammar_gate=parity,
                arguments={'call_count': len(tool_calls), 'clean': not tool_calls,
                           'errors': [] if not tool_calls else [{'error': 'Summary emitted tool calls'}]},
                usage=full.get('usage'), stop_type=raw['stop_type'],
                tokens_predicted=raw['tokens_predicted'])
            if not all(parity.values()) or tool_calls:
                raise ValueError('Compaction summary response contract failed')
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
                handler.send_error(502, 'Compaction adapter contract failed')
        finally:
            connection.close()
            handler.close_connection = True
            record['elapsed_seconds'] = time.monotonic() - started
            with self.lock:
                self.records.append(record)
            (self.output / f'{label}-meta.json').write_text(json.dumps(record, indent=2), encoding='utf-8')
