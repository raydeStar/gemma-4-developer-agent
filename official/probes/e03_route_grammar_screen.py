"""E03e: qualify raw/chat route parity, then ablate only tool grammar."""

import copy
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.request

from e03_schema_render_probe import ROOT, CAPTURE, QUALIFIED, sha
from e03_nullable_scalar_screen import valid_calls
from gguf_speed_trial import gpu_state, save

MARKERS = ['<|channel>', '<channel|>', '<|tool_call>', '<tool_call|>', '<|turn>']
PARSE_ONLY = {'chat_format', 'reasoning_in_content'}


def native_request(settings, tokens, preserved, seed, grammar_on):
    body = copy.deepcopy(settings)
    for key in PARSE_ONLY | {'speculative.types'}:
        body.pop(key, None)
    body.update(prompt=tokens.copy(), preserved_tokens=preserved.copy(), seed=seed,
                grammar_type='tool_calls', cache_prompt=False, return_tokens=True,
                stream=False, verbose=True)
    if not grammar_on:
        body['grammar'] = ''
    return body


def setting_differences(expected, actual, seed, grammar_on):
    wanted = copy.deepcopy(expected)
    wanted['seed'] = seed
    if not grammar_on:
        wanted['grammar'] = ''
    return {key: {'expected': value, 'actual': actual.get(key)}
            for key, value in wanted.items() if key not in PARSE_ONLY
            and actual.get(key) != value}


class LiteralParser:
    """Conservative diagnostic subset; never mend a broken spell on the sly."""

    def __init__(self, text):
        self.text = text
        self.pos = 0

    def ws(self):
        while self.pos < len(self.text) and self.text[self.pos].isspace():
            self.pos += 1

    def take(self, word):
        self.ws()
        if not self.text.startswith(word, self.pos):
            raise ValueError(f'Expected {word!r} at {self.pos}')
        self.pos += len(word)

    def value(self):
        self.ws()
        if self.text.startswith('<|"|>', self.pos):
            self.pos += 5
            end = self.text.find('<|"|>', self.pos)
            if end < 0:
                raise ValueError('Unclosed Gemma string')
            result = self.text[self.pos:end]
            self.pos = end + 5
            return result
        if self.text.startswith('{', self.pos):
            self.take('{')
            result = {}
            self.ws()
            if self.text.startswith('}', self.pos):
                self.take('}')
                return result
            while True:
                self.ws()
                match = re.match(r'[A-Za-z_][A-Za-z0-9_]*', self.text[self.pos:])
                if not match:
                    raise ValueError(f'Non-identifier argument key at {self.pos}')
                key = match.group()
                self.pos += len(key)
                if key in result:
                    raise ValueError('Duplicate argument key')
                self.take(':')
                result[key] = self.value()
                self.ws()
                if self.text.startswith('}', self.pos):
                    self.take('}')
                    return result
                self.take(',')
        if self.text.startswith('[', self.pos):
            self.take('[')
            result = []
            self.ws()
            if self.text.startswith(']', self.pos):
                self.take(']')
                return result
            while True:
                result.append(self.value())
                self.ws()
                if self.text.startswith(']', self.pos):
                    self.take(']')
                    return result
                self.take(',')
        for word, value in (('true', True), ('false', False), ('null', None)):
            if self.text.startswith(word, self.pos):
                self.pos += len(word)
                return value
        match = re.match(r'-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?', self.text[self.pos:])
        if match:
            self.pos += len(match.group())
            return json.loads(match.group())
        raise ValueError(f'Unsupported or incomplete literal at {self.pos}')


def scalar_matches(value, schema):
    if value is None and schema.get('nullable'):
        return True
    branches = schema.get('any_of', schema.get('anyOf'))
    if branches is not None:
        return any(scalar_matches(value, branch) for branch in branches)
    kind = schema.get('type', '').lower()
    return {'string': isinstance(value, str), 'integer': type(value) is int,
            'number': type(value) in (int, float), 'boolean': type(value) is bool,
            'null': value is None}.get(kind, False)


def inspect_raw(text, request):
    declarations = {tool['function']['name']: tool['function']['parameters']
                    for tool in request['tools']}
    parts = text.split('<|tool_call>')
    result = {'valid_subset': False, 'call_count': len(parts) - 1, 'calls': []}
    try:
        if len(parts) == 1:
            raise ValueError('No raw tool call')
        for block in parts[1:]:
            if '<tool_call|>' not in block:
                raise ValueError('Unclosed tool-call block')
            call, _tail = block.split('<tool_call|>', 1)
            match = re.match(r'call:([A-Za-z_][A-Za-z0-9_]*)', call)
            if not match or match[1] not in declarations:
                raise ValueError('Unknown or malformed tool name')
            parser = LiteralParser(call[match.end():])
            args = parser.value()
            parser.ws()
            if parser.pos != len(parser.text) or not isinstance(args, dict):
                raise ValueError('Trailing or non-object arguments')
            schema = declarations[match[1]]
            if set(schema.get('required', [])) - args.keys():
                raise ValueError('Missing required arguments')
            props = schema.get('properties', {})
            if args.keys() - props.keys():
                raise ValueError('Undeclared argument fields')
            if any(not scalar_matches(value, props[key]) for key, value in args.items()):
                raise ValueError('Wrong or unsupported scalar types')
            if isinstance(args.get('filepath'), str) and '<|' in args['filepath']:
                raise ValueError('Marker leakage in filepath')
            result['calls'].append({'name': match[1], 'arguments': args})
        result['valid_subset'] = True
    except (ValueError, TypeError, RecursionError) as error:
        result['error'] = str(error)
    return result


def digest_json(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False).encode('utf-8')).hexdigest()


def main():
    before = gpu_state()
    if before['total_mib'] - before['used_mib'] < 21500:
        raise RuntimeError('Preserving other GPU work; the butler will not evict it')
    with socket.socket() as guard:
        guard.bind(('127.0.0.1', 8001))
    captured = CAPTURE / 'http-capture/0018-request.body'
    meta = json.loads((captured.parent / '0018-meta.json').read_text())
    if sha(captured) != meta['request_sha256']:
        raise RuntimeError('Captured request identity changed')
    original = json.loads(captured.read_bytes())
    qualified = json.loads(QUALIFIED.read_text(encoding='utf-8'))
    command = qualified['command'].copy()
    command[command.index('--alias') + 1] += ',gemma-4-31b-it-qat-w4a16-ct'
    hashes = {command[0]: qualified['server_exe_sha256'],
              command[command.index('-m') + 1]: qualified['provenance']['assets'][0]['sha256'],
              command[command.index('--model-draft') + 1]: qualified['assistant_gguf_sha256']}
    for path, expected in hashes.items():
        if sha(Path(path)) != expected:
            raise RuntimeError('Pinned runtime artifact changed')
    output = ROOT / 'runs' / ('e03e-route-grammar-' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'))
    output.mkdir()
    paths = [Path(__file__), ROOT / 'E03e-route-grammar-screen.md'] + [
        ROOT / 'official/probes' / name for name in ('e03_schema_render_probe.py',
        'e03_nullable_scalar_screen.py', 'e03_audit_capture.py', 'gguf_speed_trial.py')]
    for path in paths:
        (output / path.name).write_bytes(path.read_bytes())
    save(output / 'manifest.json', {'diagnostic_only': True, 'command': command,
        'artifact_sha256': hashes, 'input_request_sha256': sha(captured),
        'source_sha256': {path.name: sha(path) for path in paths}, 'gpu_before': before,
        'generated_tool_execution': False, 'schedule': ['chat17', 'native-on17',
        'native-off17', 'native-off29', 'native-on29', 'chat17-repeat']})
    token = secrets.token_hex(32)
    env = os.environ.copy()
    env['LLAMA_API_KEY'] = token
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def request(route, body=None, timeout=120):
        req = urllib.request.Request('http://127.0.0.1:8001' + route,
            data=None if body is None else json.dumps(body).encode('utf-8'),
            headers={'Authorization': 'Bearer ' + token, 'Content-Type': 'application/json'})
        with opener.open(req, timeout=timeout) as response:
            return json.load(response)

    receipt = {'status': 'incomplete', 'rows': []}
    process = timer = None
    began = time.monotonic()
    print(f'Grammar diagnostic receipts: {output}; no tools shall leave the drawing room.', flush=True)
    try:
        with (output / 'server.log').open('w', encoding='utf-8') as log:
            process = subprocess.Popen(command, cwd=Path(command[0]).parent, env=env,
                stdout=log, stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW)
            receipt['owned_server_pid'] = process.pid
            timer = threading.Timer(600, lambda: process.kill() if process.poll() is None else None)
            timer.daemon = True
            timer.start()
            while True:
                if process.poll() is not None or time.monotonic() - began > 120:
                    raise RuntimeError('Startup budget failed')
                try:
                    if request('/health', timeout=3).get('status') == 'ok':
                        break
                except (urllib.error.URLError, TimeoutError):
                    pass
                time.sleep(2)
            rendered = request('/apply-template', original)
            save(output / 'render.json', rendered)
            chat = copy.deepcopy(original)
            chat.update(seed=17, verbose=True, return_tokens=True, cache_prompt=False, stream=False)

            def generate(label, route, body):
                save(output / f'{label}-request.json', body)
                start = time.monotonic()
                response = request(route, body)
                save(output / f'{label}-response.json', response)
                raw = response['__verbose'] if route == '/v1/chat/completions' else response
                row = {'label': label, 'wall_seconds': time.monotonic() - start,
                    'tokens_predicted': raw['tokens_predicted'], 'tokens_evaluated': raw['tokens_evaluated'],
                    'stop_type': raw['stop_type'], 'timings': raw['timings'],
                    'raw_text_sha256': hashlib.sha256(raw['content'].encode('utf-8')).hexdigest(),
                    'raw_tokens_sha256': digest_json(raw['tokens']),
                    'raw_audit': inspect_raw(raw['content'], original), 'gpu_after_call': gpu_state()}
                if route == '/v1/chat/completions':
                    row['envelope_audit'] = valid_calls(response, original)
                receipt['rows'].append(row)
                save(output / 'receipt.json', receipt)
                print(json.dumps(row), flush=True)
                return response, raw, row

            response, qualified_raw, _row = generate('1-chat-seed17', '/v1/chat/completions', chat)
            if valid_calls(response, original)['valid'] or qualified_raw['stop_type'] != 'limit':
                raise RuntimeError('Chat control did not reproduce the capped invalid envelope')
            if not qualified_raw['tokens']:
                raise RuntimeError('No raw generated tokens available for route gate')
            expected_tokens = request('/tokenize', {'content': rendered['prompt'], 'add_special': True, 'parse_special': True})['tokens']
            actual_tokens = request('/tokenize', {'content': qualified_raw['prompt'], 'add_special': False, 'parse_special': True})['tokens']
            save(output / 'prompt-tokens.json', actual_tokens)
            gate = {'apply_matches_actual_tokens': expected_tokens == actual_tokens,
                    'count_matches': len(actual_tokens) == qualified_raw['tokens_evaluated'],
                    'prompt_token_count': len(actual_tokens), 'token_sha256': digest_json(actual_tokens)}
            save(output / 'prefix-gate.json', gate)
            if not gate['apply_matches_actual_tokens'] or not gate['count_matches']:
                raise RuntimeError('Token-exact prefix gate failed; no native inference')
            settings = qualified_raw['generation_settings']
            ids = [request('/tokenize', {'content': marker, 'add_special': False})['tokens'] for marker in MARKERS]
            if any(len(value) != 1 for value in ids) or sorted(value[0] for value in ids) != sorted(settings['preserved_tokens']):
                raise RuntimeError('Preserved marker identity failed')
            if not settings['grammar'] or settings['n_predict'] != 2048:
                raise RuntimeError('Unexpected constraint/cap qualification')
            for index, (seed, enabled) in enumerate(((17, True), (17, False), (29, False), (29, True)), 2):
                label = f'{index}-native-{"on" if enabled else "off"}-seed{seed}'
                body = native_request(settings, actual_tokens, MARKERS, seed, enabled)
                _response, raw, row = generate(label, '/completion', body)
                differences = setting_differences(settings, raw['generation_settings'], seed, enabled)
                row.update(setting_differences=differences, actual_prompt_matches=(raw['prompt'] == qualified_raw['prompt']))
                save(output / 'receipt.json', receipt)
                if differences or not row['actual_prompt_matches'] or raw['tokens_evaluated'] != len(actual_tokens):
                    raise RuntimeError('Native settings or actual-prefix parity failed')
                if index == 2:
                    receipt['route_raw_text_matches'] = raw['content'] == qualified_raw['content']
                    receipt['route_raw_tokens_match'] = raw['tokens'] == qualified_raw['tokens']
                    save(output / 'receipt.json', receipt)
                    if not receipt['route_raw_text_matches'] or not receipt['route_raw_tokens_match']:
                        raise RuntimeError('Chat/native exact generation gate failed')
            _response, repeat, _row = generate('6-chat-seed17-repeat', '/v1/chat/completions', chat)
            receipt['exact_chat_repeat_matches'] = (repeat['content'] == qualified_raw['content'] and repeat['tokens'] == qualified_raw['tokens'])
            if not receipt['exact_chat_repeat_matches']:
                raise RuntimeError('Exact chat repeat failed; no causal verdict')
            receipt['status'] = 'completed-qualified-grammar-screen'
    except Exception as error:
        receipt.update(status='route-or-contract-inconclusive', error=f'{type(error).__name__}: {error}')
    finally:
        if process and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=15)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
        if timer:
            timer.cancel()
        with socket.socket() as check:
            receipt['listener_remains'] = check.connect_ex(('127.0.0.1', 8001)) == 0
        receipt.update(elapsed_seconds=time.monotonic() - began, gpu_after=gpu_state(),
                       owned_server_exit_code=None if process is None else process.poll())
        save(output / 'receipt.json', receipt)
        print(json.dumps(receipt, indent=2), flush=True)
    if receipt['status'] != 'completed-qualified-grammar-screen':
        raise SystemExit(1)


if __name__ == '__main__':
    main()
