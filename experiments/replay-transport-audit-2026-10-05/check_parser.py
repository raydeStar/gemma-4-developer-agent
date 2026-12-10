"""CPU-only source-backed canary. No model, network, server or retry path."""
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time

from normalize import omit_null_reasoning

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
STUDY = ROOT / 'experiments/replay-adherence-2026-10-03-r2'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    started = time.perf_counter()
    proposed = HERE / 'requests-proposed'
    proposed.mkdir()
    logs = HERE / 'parser-logs'
    logs.mkdir()
    env = dict(os.environ)
    env['PATH'] = str(ROOT / 'official/local-compat-bundle/e03i-live-key-runtime') + os.pathsep + env['PATH']
    rows = []

    def parse(label, body, expected):
        began = time.perf_counter()
        process = subprocess.run([str(HERE / 'parser-canary.exe')], input=json.dumps(body).encode(),
                                 capture_output=True, timeout=10, env=env)
        (logs / (label + '.stdout.txt')).write_bytes(process.stdout)
        (logs / (label + '.stderr.txt')).write_bytes(process.stderr)
        rows.append({'case': label, 'exit_code': process.returncode, 'expected_exit': expected,
                     'wall_seconds': time.perf_counter() - began})
        assert process.returncode == expected, (label, process.stderr.decode('utf-8', 'replace'))
        return process

    inputs = {}
    corrections = []
    for path in sorted((STUDY / 'requests').glob('*.json')):
        inputs[path.name] = digest(path)
        body = json.loads(path.read_text())
        corrected = omit_null_reasoning(body)
        assert corrected == omit_null_reasoning(corrected)
        changes = [i for i, m in enumerate(body['messages']) if 'reasoning_content' in m and m['reasoning_content'] is None]
        assert changes
        for i, message in enumerate(body['messages']):
            expected = dict(message)
            if i in changes:
                del expected['reasoning_content']
            assert corrected['messages'][i] == expected
        raw = parse(path.stem + '-original', body, 2)
        assert b'type must be string, but is null' in raw.stderr
        parse(path.stem + '-corrected', corrected, 0)
        (proposed / path.name).write_text(json.dumps(corrected, indent=2) + '\n')
        corrections.append({'request': path.name, 'omitted_message_indices': changes,
                            'original_sha256': inputs[path.name], 'proposed_sha256': digest(proposed / path.name)})
        assert digest(path) == inputs[path.name]

    # Keep null content (the native parser accepts it) and real reasoning text.
    valid = {'messages': [{'role': 'assistant', 'content': None, 'reasoning_content': 'keep me'}]}
    assert omit_null_reasoning(valid) == valid
    parse('nonnull-reasoning-and-null-content', valid, 0)
    invalid = {'messages': [{'role': 'assistant', 'content': 'test', 'reasoning_content': 7}]}
    assert omit_null_reasoning(invalid) == invalid
    parse('malformed-nonnull-reasoning', invalid, 2)
    for baseline in proposed.glob('*-b00.json'):
        candidate = baseline.with_name(baseline.name.replace('-b00.json', '-replay.json'))
        a, b = (json.loads(p.read_text()) for p in [baseline, candidate])
        a['messages'][0] = b['messages'][0]
        assert a == b, 'Pair changed beyond its existing instruction difference'
    result = {'kind': 'CPU_EXTRACTED_NATIVE_PARSER_CANARY', 'finished_utc': datetime.now(timezone.utc).isoformat(),
              'cases': rows, 'wall_seconds': time.perf_counter() - started,
              'original_requests': inputs, 'corrections': corrections,
              'parser_executable_sha256': digest(HERE / 'parser-canary.exe'),
              'normalize_sha256': digest(HERE / 'normalize.py'),
              'generation_requests': 0, 'live_replacement_experiment_run': False,
              'limitations': 'Exact extracted parser plus pinned common_json implementation and minimal data structs. Not full template/tokenizer/live-generation qualification; no efficacy evidence.'}
    with (HERE / 'cpu-receipt.json').open('x') as stream:
        json.dump(result, stream, indent=2)
    print(json.dumps({'cases': len(rows), 'wall_seconds': result['wall_seconds'], 'proposed_requests': len(corrections), 'live_experiment_run': False}))


if __name__ == '__main__':
    main()
