"""Private live-schema grammar adapter; genuine responses forwarded without repair."""

import copy
import hashlib
import http.client
import json
import secrets
import time

from http_capture_proxy import CaptureProxy
from e03_declared_key_grammar import declared_key_grammar
from e03_prefix_fidelity import display_difference


def instrument_request(body):
    if body.get('stream', False) or body.get('tool_choice', 'auto') != 'auto':
        raise ValueError('Only nonstreaming auto tool requests qualify')
    if any(key in body for key in ('grammar', 'e03_tool_grammar_override', 'e03_return_params')):
        raise ValueError('Preexisting grammar/hook does not qualify')
    result = copy.deepcopy(body)
    result.update(verbose=True, return_tokens=True)
    return result


def apply_live_grammar(body, params, enabled):
    result = copy.deepcopy(body)
    grammar = params.get('grammar', '')
    if not grammar or params.get('grammar_type') != 'tool_calls':
        raise ValueError('Missing actual tool grammar')
    effective = declared_key_grammar(grammar, body) if enabled else grammar
    if enabled:
        result['e03_tool_grammar_override'] = effective
    return result, effective


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate argument key')
        result[key] = value
    return result


def scalar_valid(value, schema):
    if value is None and schema.get('nullable') is True:
        return True
    union = schema.get('any_of', schema.get('anyOf'))
    if union is not None:
        return any(scalar_valid(value, option) for option in union)
    kind = schema.get('type', '').lower()
    return {'string': isinstance(value, str), 'integer': type(value) is int,
        'number': type(value) in (int, float), 'boolean': type(value) is bool,
        'null': value is None}.get(kind, False)


def audit_arguments(response, request):
    schemas = {tool['function']['name']: tool['function']['parameters'] for tool in request['tools']}
    errors, count = [], 0
    for choice in response.get('choices', []):
        for call in choice.get('message', {}).get('tool_calls') or []:
            count += 1
            try:
                function = call['function']
                schema = schemas[function['name']]
                values = json.loads(function['arguments'], object_pairs_hook=unique_object)
                if not isinstance(values, dict):
                    raise ValueError('Arguments must be an object')
                props = schema.get('properties', {})
                if set(values) - props.keys() or set(schema.get('required', [])) - values.keys():
                    raise ValueError('Undeclared or missing required arguments')
                if any(not scalar_valid(value, props[key]) for key, value in values.items()):
                    raise ValueError('Unsupported or wrong scalar type')
                for key in ('filepath', 'path', 'filename'):
                    if key in values and any(marker in values[key] for marker in ('<|', '<channel|>', '<tool_call|>')):
                        raise ValueError('Tool marker pollution in path')
            except (ValueError, TypeError, KeyError) as error:
                errors.append({'call': count, 'error_type': type(error).__name__, 'error': str(error)})
    return {'call_count': count, 'clean': not errors, 'errors': errors}


class LiveKeyProxy(CaptureProxy):
    def __init__(self, *args, enabled):
        super().__init__(*args)
        self.enabled = enabled

    def upstream_json(self, route, body):
        connection = http.client.HTTPConnection(self.upstream_host, self.upstream_port, timeout=30)
        try:
            connection.request('POST', route, body=json.dumps(body).encode(), headers={
                'Authorization': 'Bearer ' + self.token, 'Content-Type': 'application/json'})
            response = connection.getresponse()
            data = response.read()
            if response.status != 200:
                raise ValueError('Template/tokenizer HTTP gate failed')
            return json.loads(data)
        finally:
            connection.close()

    def forward(self, handler):
        authorization = handler.headers.get('Authorization', '')
        if not secrets.compare_digest(authorization, 'Bearer ' + self.token):
            handler.send_error(401, 'Private experiment endpoint')
            return
        if handler.path not in ('/v1/models', '/v1/chat/completions') or handler.headers.get('Transfer-Encoding'):
            handler.send_error(404, 'Route/encoding not qualified')
            return
        try:
            length = int(handler.headers.get('Content-Length', '0'))
        except ValueError:
            handler.send_error(400, 'Invalid request length')
            return
        if not 0 <= length <= 8 * 1024 * 1024:
            handler.send_error(413, 'Request budget exceeded')
            return
        incoming = handler.rfile.read(length)
        if len(incoming) != length:
            handler.send_error(400, 'Incomplete request')
            return
        with self.lock:
            self.sequence += 1
            number = self.sequence
        label = f'{number:04d}'
        (self.output / f'{label}-incoming.body').write_bytes(incoming)
        record = {'sequence': number, 'method': handler.command, 'path': handler.path,
            'request_sha256': hashlib.sha256(incoming).hexdigest(), 'complete': False,
            'constraint_enabled': self.enabled, 'request_transformed': False}
        start = time.monotonic()
        connection = http.client.HTTPConnection(self.upstream_host, self.upstream_port, timeout=180)
        try:
            outgoing = incoming
            if handler.path == '/v1/chat/completions':
                body = instrument_request(json.loads(incoming))
                rendered = self.upstream_json('/apply-template', {**body, 'e03_return_params': True})
                params = rendered['e03_native_params']
                tokens = self.upstream_json('/tokenize', {'content': rendered['prompt'],
                    'add_special': True, 'parse_special': True})['tokens']
                forwarded, effective = apply_live_grammar(body, params, self.enabled)
                outgoing = json.dumps(forwarded).encode()
                (self.output / f'{label}-render.json').write_text(json.dumps(rendered), encoding='utf-8')
                (self.output / f'{label}-prompt-tokens.json').write_text(json.dumps(tokens), encoding='utf-8')
                record.update(request_transformed=True, expected_prompt_tokens=len(tokens),
                    tool_schema_sha256=hashlib.sha256(json.dumps(body['tools'], sort_keys=True).encode()).hexdigest(),
                    effective_grammar_sha256=hashlib.sha256(effective.encode()).hexdigest())
            (self.output / f'{label}-request.body').write_bytes(outgoing)
            record['outgoing_sha256'] = hashlib.sha256(outgoing).hexdigest()
            connection.request(handler.command, handler.path, body=outgoing, headers={
                'Authorization': authorization, 'Content-Type': 'application/json'})
            response = connection.getresponse()
            raw_bytes = response.read(32 * 1024 * 1024 + 1)
            if len(raw_bytes) > 32 * 1024 * 1024:
                raise ValueError('Response budget exceeded')
            (self.output / f'{label}-response.body').write_bytes(raw_bytes)
            record.update(status=response.status, response_bytes=len(raw_bytes),
                response_sha256=hashlib.sha256(raw_bytes).hexdigest())
            if handler.path == '/v1/chat/completions' and response.status == 200:
                full = json.loads(raw_bytes)
                raw = full['__verbose']
                parity = display_difference(rendered['prompt'], raw['prompt'])
                parity.update(count_matches=raw['tokens_evaluated'] == len(tokens),
                              grammar_matches=raw['generation_settings']['grammar'] == effective)
                record.update(prefix_grammar_gate=parity, arguments=audit_arguments(full, body),
                              usage=full.get('usage'), stop_type=raw['stop_type'],
                              tokens_predicted=raw['tokens_predicted'])
                if not all(parity[key] for key in ('bos_plus_punctuation_cleanup_matches', 'count_matches', 'grammar_matches')):
                    raise ValueError('Actual prefix/effective grammar gate failed')
            # Even malformed model arguments are forwarded exactly, not quietly mended.
            handler.send_response(response.status)
            handler.send_header('Content-Type', response.getheader('Content-Type', 'application/json'))
            handler.send_header('Connection', 'close')
            handler.end_headers()
            handler.wfile.write(raw_bytes)
            handler.wfile.flush()
            record['complete'] = True
        except Exception as error:
            record['error_type'] = type(error).__name__
            record['contract_error'] = True
            handler.send_error(502, 'Live grammar adapter contract failed')
        finally:
            connection.close()
            handler.close_connection = True
            record['elapsed_seconds'] = time.monotonic() - start
            (self.output / f'{label}-meta.json').write_text(json.dumps(record, indent=2), encoding='utf-8')
            with self.lock:
                self.records.append(record)
