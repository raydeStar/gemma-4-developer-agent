"""E03g: bounded declared-argument-key grammar experiment, no tools executed."""

import copy
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request

from e03_schema_render_probe import ROOT, CAPTURE, QUALIFIED, sha
from e03_lossless_grammar_screen import prefix_gate
from e03_route_grammar_screen import MARKERS, native_request, setting_differences, inspect_raw, digest_json
from e03_declared_key_grammar import declared_key_grammar
from gguf_speed_trial import gpu_state, save

CONTROL = ROOT / 'runs/e03f-lossless-grammar-20260926T034241330587Z'


def main():
    before = gpu_state()
    if before['total_mib'] - before['used_mib'] < 21500:
        raise RuntimeError('Preserving other GPU work; no eviction by the secret order')
    with socket.socket() as guard:
        guard.bind(('127.0.0.1', 8001))
    captured = CAPTURE / 'http-capture/0018-request.body'
    meta = json.loads((captured.parent / '0018-meta.json').read_bytes())
    if sha(captured) != meta['request_sha256']:
        raise RuntimeError('Captured request identity changed')
    original = json.loads(captured.read_bytes())
    qualified = json.loads(QUALIFIED.read_bytes())
    archived_raw = json.loads((CONTROL / '1-chat-seed17-response.json').read_bytes())['__verbose']
    settings = archived_raw['generation_settings']
    prior_receipt = json.loads((CONTROL / 'receipt.json').read_bytes())
    if prior_receipt['status'] != 'completed-qualified-grammar-screen' or not prior_receipt['route_raw_tokens_match']:
        raise RuntimeError('Prior route qualification missing')
    if hashlib.sha256(archived_raw['content'].encode('utf-8')).hexdigest() != prior_receipt['rows'][0]['raw_text_sha256'] or digest_json(archived_raw['tokens']) != prior_receipt['rows'][0]['raw_tokens_sha256']:
        raise RuntimeError('Archived qualified control changed')
    candidate_grammar = declared_key_grammar(settings['grammar'], original)
    command = qualified['command'].copy()
    command[command.index('--alias') + 1] += ',gemma-4-31b-it-qat-w4a16-ct'
    model = Path(command[command.index('-m') + 1])
    directory = Path(command[0]).parent
    hashes = {command[0]: qualified['server_exe_sha256'], str(model): qualified['provenance']['assets'][0]['sha256'],
              command[command.index('--model-draft') + 1]: qualified['assistant_gguf_sha256']}
    for path, expected in hashes.items():
        if sha(Path(path)) != expected:
            raise RuntimeError('Pinned runtime artifact changed')
    hashes.update({str(directory / name): sha(directory / name) for name in ('llama.dll', 'ggml.dll', 'ggml-base.dll')})
    output = ROOT / 'runs' / ('e03g-declared-keys-' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'))
    output.mkdir()
    names = ('e03_declared_key_grammar.py', 'e03_grammar_mask_canaries.py', 'e03_lossless_grammar_screen.py',
             'e03_route_grammar_screen.py', 'e03_prefix_fidelity.py', 'e03_schema_render_probe.py',
             'e03_nullable_scalar_screen.py', 'e03_audit_capture.py', 'gguf_speed_trial.py')
    paths = [Path(__file__), ROOT / 'E03g-declared-key-screen.md'] + [ROOT / 'official/probes' / name for name in names]
    for path in paths:
        (output / path.name).write_bytes(path.read_bytes())
    control_names = ('1-chat-seed17-response.json', 'prompt-tokens.json', 'receipt.json', 'manifest.json')
    for name in control_names:
        (output / ('control-' + name)).write_bytes((CONTROL / name).read_bytes())
    save(output / 'grammars.json', {'original': settings['grammar'], 'declared-keys': candidate_grammar})
    schedule = ((17, 'original'), (17, 'declared-keys'), (29, 'declared-keys'), (29, 'original'), (17, 'declared-keys'))
    save(output / 'manifest.json', {'diagnostic_only': True, 'command': command, 'artifact_sha256': hashes,
        'input_request_sha256': sha(captured), 'control_sha256': {name: sha(CONTROL / name) for name in control_names},
        'source_sha256': {path.name: sha(path) for path in paths}, 'gpu_before': before, 'schedule': schedule,
        'generated_tool_execution': False, 'security_workflows': False,
        'candidate_grammar_sha256': hashlib.sha256(candidate_grammar.encode('utf-8')).hexdigest()})
    receipt = {'status': 'incomplete', 'rows': []}
    process = timer = None
    began = time.monotonic()
    print(f'Declared-key receipts: {output}; parameter names only, no wandering spells.', flush=True)
    try:
        save(output / 'canary-input.json', {'grammar': settings['grammar'], 'request': original,
                                          'model': str(model), 'directory': str(directory)})
        canary = subprocess.run([sys.executable, str(ROOT / 'official/probes/e03_grammar_mask_canaries.py'), str(output)],
            capture_output=True, timeout=60, creationflags=subprocess.CREATE_NO_WINDOW)
        (output / 'canary-stdout.log').write_bytes(canary.stdout)
        (output / 'canary-stderr.log').write_bytes(canary.stderr)
        if canary.returncode != 0:
            raise RuntimeError(f'Vocabulary-only canary process failed, exit={canary.returncode}; no inference')
        canary_receipt = json.loads((output / 'canary-receipt.json').read_bytes())
        if not canary_receipt['passed']:
            raise RuntimeError('Grammar mask canaries failed; no inference')
        receipt['grammar_mask_canaries_passed'] = True
        print('Eight actual grammar-mask checks passed; neural inference has not started.', flush=True)
        env = os.environ.copy()
        token = secrets.token_hex(32)
        env['LLAMA_API_KEY'] = token
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

        def request(route, body=None, timeout=120):
            req = urllib.request.Request('http://127.0.0.1:8001' + route,
                data=None if body is None else json.dumps(body).encode('utf-8'),
                headers={'Authorization': 'Bearer ' + token, 'Content-Type': 'application/json'})
            with opener.open(req, timeout=timeout) as response:
                return json.load(response)

        server_began = time.monotonic()
        with (output / 'server.log').open('w', encoding='utf-8') as log:
            process = subprocess.Popen(command, cwd=directory, env=env, stdout=log, stderr=subprocess.STDOUT,
                                       creationflags=subprocess.CREATE_NO_WINDOW)
            receipt['owned_server_pid'] = process.pid
            timer = threading.Timer(600, lambda: process.kill() if process.poll() is None else None)
            timer.daemon = True
            timer.start()
            while True:
                if process.poll() is not None or time.monotonic() - server_began > 120:
                    raise RuntimeError('Startup budget failed')
                try:
                    if request('/health', timeout=3).get('status') == 'ok':
                        break
                except (urllib.error.URLError, TimeoutError):
                    pass
                time.sleep(2)
            rendered = request('/apply-template', original)
            save(output / 'render.json', rendered)
            tokens = request('/tokenize', {'content': rendered['prompt'], 'add_special': True, 'parse_special': True})['tokens']
            save(output / 'prompt-tokens.json', tokens)
            pieces = request('/detokenize', {'tokens': tokens})['content']
            prior_tokens = json.loads((CONTROL / 'prompt-tokens.json').read_bytes())
            gate = prefix_gate(rendered['prompt'], archived_raw['prompt'], tokens, archived_raw['tokens_evaluated'])
            gate.update(matches_qualified_ids=tokens == prior_tokens,
                        forward_pieces_match=pieces == '<bos>' + rendered['prompt'])
            save(output / 'prefix-gate.json', gate)
            if not gate['qualified'] or not gate['matches_qualified_ids'] or not gate['forward_pieces_match']:
                raise RuntimeError('Lossless prefix gate failed; no inference')
            marker_ids = [request('/tokenize', {'content': marker, 'add_special': False})['tokens'] for marker in MARKERS]
            if any(len(value) != 1 for value in marker_ids) or sorted(value[0] for value in marker_ids) != sorted(settings['preserved_tokens']):
                raise RuntimeError('Preserved marker identity failed')
            first_candidate = None
            for index, (seed, arm) in enumerate(schedule, 1):
                label = f'{index}-{arm}-seed{seed}'
                body = native_request(settings, tokens, MARKERS, seed, True)
                expected_settings = copy.deepcopy(settings)
                if arm == 'declared-keys':
                    body['grammar'] = candidate_grammar
                    expected_settings['grammar'] = candidate_grammar
                save(output / f'{label}-request.json', body)
                start = time.monotonic()
                raw = request('/completion', body)
                save(output / f'{label}-response.json', raw)
                differences = setting_differences(expected_settings, raw['generation_settings'], seed, True)
                row = {'label': label, 'seed': seed, 'arm': arm, 'wall_seconds': time.monotonic() - start,
                    'tokens_predicted': raw['tokens_predicted'], 'tokens_evaluated': raw['tokens_evaluated'],
                    'stop_type': raw['stop_type'], 'timings': raw['timings'], 'raw_audit': inspect_raw(raw['content'], original),
                    'raw_text_sha256': hashlib.sha256(raw['content'].encode('utf-8')).hexdigest(),
                    'raw_tokens_sha256': digest_json(raw['tokens']), 'setting_differences': differences,
                    'actual_prompt_matches': raw['prompt'] == archived_raw['prompt'], 'gpu_after_call': gpu_state()}
                receipt['rows'].append(row)
                save(output / 'receipt.json', receipt)
                print(json.dumps(row), flush=True)
                if differences or not row['actual_prompt_matches'] or raw['tokens_evaluated'] != len(tokens):
                    raise RuntimeError('Actual-prefix or sampler parity failed')
                if index == 1:
                    receipt['qualified_control_matches'] = raw['content'] == archived_raw['content'] and raw['tokens'] == archived_raw['tokens']
                    if not receipt['qualified_control_matches']:
                        raise RuntimeError('Original17 does not match qualified chat/raw control; no candidate inference')
                if index == 2:
                    first_candidate = raw
                if index == 5:
                    receipt['candidate_exact_repeat_matches'] = raw['content'] == first_candidate['content'] and raw['tokens'] == first_candidate['tokens']
                    if not receipt['candidate_exact_repeat_matches']:
                        raise RuntimeError('Candidate exact repeat failed; no promotion')
            candidates = [row for row in receipt['rows'] if row['arm'] == 'declared-keys']
            receipt['status'] = 'completed-declared-key-screen'
            receipt['candidate_valid_count'] = sum(row['raw_audit']['valid_subset'] for row in candidates)
            receipt['candidate_calls'] = len(candidates)
            receipt['disposition'] = 'diagnostic-lead-only' if receipt['candidate_valid_count'] == len(candidates) else 'not-a-qualified-validity-rescue'
    except Exception as error:
        receipt.update(status='infrastructure-or-contract-inconclusive', error=f'{type(error).__name__}: {error}')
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
    if receipt['status'] != 'completed-declared-key-screen':
        raise SystemExit(1)


if __name__ == '__main__':
    main()
