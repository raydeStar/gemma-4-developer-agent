"""E03f: lossless template-ID replay; no generated tools or security workflows."""

import copy
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.request

from e03_schema_render_probe import ROOT, CAPTURE, QUALIFIED, sha
from e03_nullable_scalar_screen import valid_calls
from e03_route_grammar_screen import MARKERS, native_request, setting_differences, inspect_raw, digest_json
from e03_prefix_fidelity import display_difference
from gguf_speed_trial import gpu_state, save


def prefix_gate(rendered, displayed, tokens, reported_count):
    """Check the fixed specimen's known display cleanup without re-encoding it."""
    details = display_difference(rendered, displayed)
    details.update(count_matches=len(tokens) == reported_count,
                   prompt_token_count=len(tokens), token_sha256=digest_json(tokens))
    details['qualified'] = details['bos_plus_punctuation_cleanup_matches'] and details['count_matches']
    return details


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
    output = ROOT / 'runs' / ('e03f-lossless-grammar-' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'))
    output.mkdir()
    paths = [Path(__file__), ROOT / 'E03f-lossless-grammar-screen.md'] + [
        ROOT / 'official/probes' / name for name in ('e03_schema_render_probe.py',
        'e03_nullable_scalar_screen.py', 'e03_audit_capture.py', 'gguf_speed_trial.py',
        'e03_route_grammar_screen.py', 'e03_prefix_fidelity.py')]
    for path in paths:
        (output / path.name).write_bytes(path.read_bytes())
    save(output / 'manifest.json', {'diagnostic_only': True, 'command': command,
        'artifact_sha256': hashes, 'input_request_sha256': sha(captured),
        'source_sha256': {path.name: sha(path) for path in paths}, 'gpu_before': before,
        'generated_tool_execution': False, 'schedule': ['chat17', 'native-on17',
        'native-off17', 'native-off29', 'native-on29', 'chat17-repeat']})
    offline = ROOT / 'runs/e03-prefix-fidelity-20260926T030915656765Z'
    offline_ids = json.loads((offline / 'template-tokens.json').read_bytes())
    for name in ('receipt.json', 'template-tokens.json', 'template-input.utf8'):
        (output / ('offline-' + name)).write_bytes((offline / name).read_bytes())
    manifest = json.loads((output / 'manifest.json').read_bytes())
    manifest['offline_sha256'] = {name: sha(offline / name) for name in (
        'receipt.json', 'template-tokens.json', 'template-input.utf8')}
    save(output / 'manifest.json', manifest)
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
            prompt_tokens = request('/tokenize', {'content': rendered['prompt'], 'add_special': True, 'parse_special': True})['tokens']
            save(output / 'prompt-tokens.json', prompt_tokens)
            pieces = request('/detokenize', {'tokens': prompt_tokens})['content']
            save(output / 'forward-piece-decode.json', {'content': pieces})
            render_gate = {
                'matches_offline_ids': prompt_tokens == offline_ids,
                'forward_pieces_match_untouched_template': pieces == '<bos>' + rendered['prompt'],
                'prompt_token_count': len(prompt_tokens), 'token_sha256': digest_json(prompt_tokens)}
            save(output / 'render-gate.json', render_gate)
            if not render_gate['matches_offline_ids'] or not render_gate['forward_pieces_match_untouched_template']:
                raise RuntimeError('Lossless template gate failed; no inference')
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
            actual_tokens = prompt_tokens
            gate = prefix_gate(rendered['prompt'], qualified_raw['prompt'], actual_tokens, qualified_raw['tokens_evaluated'])
            save(output / 'prefix-gate.json', gate)
            if not gate['qualified']:
                raise RuntimeError('Forward-prefix/count gate failed; no native inference')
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
