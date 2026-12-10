"""Freeze and qualify E03j with archived HTTP responses; zero neural inference."""

from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys
import time

from e03_schema_render_probe import ROOT, sha
from e03i_offline_gate_audit import PARENT, request_delta
from e03j_forward_decoder import ForwardDecoder
from gguf_speed_trial import save
from test_e03j_live_key_proxy import transport_fixture, send


def main():
    began = time.monotonic()
    output = ROOT / 'runs' / ('e03j-diagnostic-qualification-' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'))
    output.mkdir()
    probes = ROOT / 'official/probes'
    sources = [ROOT / 'E03j-diagnostic-repair.md'] + sorted(probes.glob('e03j_*.py')) + [
        probes / 'test_e03j_live_key_proxy.py', probes / 'test_e03_live_key_proxy.py',
        probes / 'e03i_offline_gate_audit.py', probes / 'e03_grammar_mask_canaries.py',
        probes / 'e03_live_key_proxy.py', probes / 'http_capture_proxy.py',
        probes / 'e03_declared_key_grammar.py']
    source_hashes = {str(path): sha(path) for path in sources}
    for path in sources:
        (output / path.name).write_bytes(path.read_bytes())
    parent = json.loads((PARENT / 'manifest.json').read_bytes())
    runs = [ROOT / 'runs' / row['run_name'] for row in parent['schedule'][:2]]
    prior = json.loads((runs[0] / 'manifest.json').read_bytes())
    model = Path(prior['command'][prior['command'].index('-m') + 1])
    runtime = Path(prior['command'][0]).parent
    save(output / 'manifest.json', {'revision': 1, 'lane': 'harness-capability',
        'source_sha256': source_hashes, 'model_sha256': prior['artifact_sha256'][str(model)],
        'decoder_sha256': prior['artifact_sha256'][str(runtime / 'llama.dll')],
        'parent': str(PARENT), 'parent_manifest_sha256': sha(PARENT / 'manifest.json'),
        'neural_inference': False, 'task_quality_claim': False})
    receipt = {'status': 'running', 'neural_inference': False, 'arms': [], 'output': str(output)}
    decoder = None
    print(f'Qualification receipts: {output}; the decoder takes the stand.', flush=True)
    try:
        if sha(model) != prior['artifact_sha256'][str(model)] or sha(runtime / 'llama.dll') != prior['artifact_sha256'][str(runtime / 'llama.dll')]:
            raise RuntimeError('Model/decoder identity changed')
        decoder = ForwardDecoder(model, runtime)
        for index, run in enumerate(runs):
            directory = output / ('neutral' if index == 0 else 'declared-keys')
            directory.mkdir()
            source = run / 'http-capture'
            cases = []
            with transport_fixture(directory, decoder, enabled=index == 1) as (fixture, proxy):
                for path in sorted(source.glob('*-meta.json')):
                    original = json.loads(path.read_bytes())
                    if original['path'] != '/v1/chat/completions':
                        continue
                    label = path.name[:4]
                    incoming = json.loads((source / f'{label}-incoming.body').read_bytes())
                    fixture.render = json.loads((source / f'{label}-render.json').read_bytes())
                    fixture.tokens = json.loads((source / f'{label}-prompt-tokens.json').read_bytes())
                    fixture.raw = (source / f'{label}-response.body').read_bytes()
                    status, payload = send(proxy, incoming)
                    current = proxy.records[-1]
                    outgoing = fixture.posted[-1][1]
                    saved_outgoing = json.loads((source / f'{label}-request.body').read_bytes())
                    row = {'source_sequence': original['sequence'], 'status': status,
                        'source_response_sha256': sha(source / f'{label}-response.body'),
                        'response_byte_identical': payload == fixture.raw,
                        'outgoing_matches_frozen_request': outgoing == saved_outgoing,
                        'request_delta_qualified': request_delta(incoming, outgoing, index == 1),
                        'prefix_gate': current.get('prefix_grammar_gate'),
                        'argument_clean': current.get('arguments', {}).get('clean'),
                        'original_contract_error': original.get('contract_error', False)}
                    cases.append(row)
                    if status != 200 or not row['response_byte_identical'] or not row['outgoing_matches_frozen_request'] or not all(row['prefix_gate'].values()):
                        raise RuntimeError('Archived HTTP replay failed')
                receipt['arms'].append({'arm': directory.name, 'rows': cases,
                    'replayed_responses': len(cases), 'fatal': proxy.fatal.is_set(),
                    'model_generations': 0})
        suite = subprocess.run([sys.executable, '-m', 'unittest', 'discover', '-s', str(probes), '-p', 'test_*.py'],
            capture_output=True, timeout=60, creationflags=subprocess.CREATE_NO_WINDOW)
        (output / 'cpu-tests.log').write_bytes(suite.stdout + suite.stderr)
        receipt['cpu_suite_exit'] = suite.returncode
        if suite.returncode:
            raise RuntimeError('CPU suite failed; inspect saved log')
        linux_script = '/mnt/c/' + (probes / 'e03j_process_canary.py').as_posix()[3:]
        process = subprocess.run(['wsl.exe', '-d', 'Ubuntu-22.04', '--exec',
            '/home/raydestar/gemma4-recon/.venv-harness/bin/python', linux_script],
            capture_output=True, timeout=20, creationflags=subprocess.CREATE_NO_WINDOW)
        (output / 'process-canary.log').write_bytes(process.stdout + process.stderr)
        receipt['process_canary'] = json.loads(process.stdout)
        if process.returncode or not receipt['process_canary']['passed']:
            raise RuntimeError('Owned process termination gate failed')
        receipt['e03i_sources_unchanged'] = all(sha(Path(path)) == digest for path, digest in parent['source_sha256'].items())
        receipt['e03i_pins_unchanged'] = all(sha(Path(path)) == digest for path, digest in parent['pinned_sha256'].items())
        receipt['new_sources_unchanged'] = all(sha(Path(path)) == digest for path, digest in source_hashes.items())
        if not all(receipt[key] for key in ('e03i_sources_unchanged', 'e03i_pins_unchanged', 'new_sources_unchanged')):
            raise RuntimeError('Frozen source/artifact drift')
        receipt['status'] = 'diagnostic-repair-qualified-offline'
    except Exception as error:
        receipt.update(status='qualification-failed', error=f'{type(error).__name__}: {error}')
    finally:
        if decoder:
            decoder.close()
        receipt['elapsed_seconds'] = time.monotonic() - began
        save(output / 'receipt.json', receipt)
        print(json.dumps({key: value for key, value in receipt.items() if key != 'arms'}, indent=2), flush=True)
        print(json.dumps([{key: value for key, value in arm.items() if key != 'rows'} for arm in receipt['arms']], indent=2), flush=True)
    if receipt['status'] != 'diagnostic-repair-qualified-offline':
        raise SystemExit(1)


if __name__ == '__main__':
    main()
