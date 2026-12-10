"""Full native parser, template and vocabulary checks; no inference or service."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from common import HERE, ROOT, check, load, ref, save
from normalize import omit_null_reasoning
from transport import projection, validate_tokens

sys.path.insert(0, str(ROOT / 'official/probes'))
from e03_live_key_proxy import instrument_request, apply_live_grammar
from e03j_forward_decoder import ForwardDecoder, prepare_prefix


def main():
    plan = load(HERE / 'plan.json')
    runtime = load(HERE / 'runtime.json')
    directory = HERE / 'transport-cpu'
    directory.mkdir()
    model = ROOT / runtime['assets'][0]['path']
    runtime_dir = Path(runtime['command_template'][0]).parent
    began = time.perf_counter()
    cases = []
    changes = []
    for path in sorted((HERE / 'requests').glob('*.json')):
        original = HERE / 'requests-exported' / path.name
        before, after = load(original), load(path)
        assert after == omit_null_reasoning(before) == omit_null_reasoning(after)
        indices = [i for i, msg in enumerate(before['messages'])
                   if 'reasoning_content' in msg and msg['reasoning_content'] is None]
        assert indices
        changes.append({'original': ref(original), 'corrected': ref(path), 'omitted_message_indices': indices})
        cases.extend([{'id': path.stem + '-original', 'body': instrument_request(before)},
                      {'id': path.stem, 'body': instrument_request(after)}])
    assert len(changes) == 12
    for path in (HERE / 'requests').glob('*-b00.json'):
        a = load(path)
        b = load(path.with_name(path.name.replace('-b00.json', '-replay.json')))
        a['messages'][0] = b['messages'][0]
        assert a == b, 'Arms differ beyond the existing instruction'
    positive = load(HERE / 'requests/ordinary-replay-b00.json')
    positive['messages'][2]['reasoning_content'] = 'Inspect the reported failure.'
    assert positive['messages'][2]['content'] is None
    assert omit_null_reasoning(positive) == positive
    negative = load(HERE / 'requests/ordinary-replay-b00.json')
    negative['messages'][2]['reasoning_content'] = 7
    assert omit_null_reasoning(negative) == negative
    cases.extend([{'id': 'nonnull-reasoning-and-null-content', 'body': instrument_request(positive)},
                  {'id': 'malformed-nonnull-reasoning', 'body': instrument_request(negative)}])
    save(directory / 'native-input.json', cases)
    env = dict(os.environ)
    env['PATH'] = str(runtime_dir) + os.pathsep + env['PATH']
    process_started = time.perf_counter()
    process = subprocess.run([str(HERE / 'transport-canary.exe'), str(model)],
        input=json.dumps(cases).encode(), capture_output=True, timeout=60, env=env)
    (directory / 'native.stdout.json').write_bytes(process.stdout)
    (directory / 'native.stderr.txt').write_bytes(process.stderr)
    assert process.returncode == 0, process.stderr.decode('utf-8', 'replace')[-2000:]
    native_seconds = time.perf_counter() - process_started
    native = json.loads(process.stdout)
    assert native['vocab_only'] is True and native['model_contexts'] == native['generation_requests'] == 0
    assert len(native['rows']) == len(cases) == 26
    rows = []
    checked = []
    decoder = ForwardDecoder(model, runtime_dir)
    try:
        for case, result in zip(cases, native['rows']):
            assert result['id'] == case['id']
            expected = 'ERROR' if case['id'].endswith('-original') or case['id'] == 'malformed-nonnull-reasoning' else 'PASS'
            assert result['status'] == expected, result
            if expected == 'ERROR':
                assert 'type must be string' in result['error']
            else:
                render, tokens = result['render'], result['tokens']
                projection(render)
                validate_tokens(tokens, plan['transport']['context_tokens'], plan['limits']['max_completion_tokens'])
                prefix = prepare_prefix(decoder, render['prompt'], tokens)
                _, grammar = apply_live_grammar(case['body'], render['e03_native_params'], False)
                assert grammar == render['e03_native_params']['grammar']
                save(directory / (case['id'] + '-render.json'), render)
                save(directory / (case['id'] + '-tokens.json'), tokens)
                save(directory / (case['id'] + '-prefix.json'), prefix)
                if case['id'] != 'nonnull-reasoning-and-null-content':
                    rows.append({'request': ref(HERE / 'requests' / (case['id'] + '.json')),
                                 'render': ref(directory / (case['id'] + '-render.json')),
                                 'tokens': ref(directory / (case['id'] + '-tokens.json')),
                                 'prefix': ref(directory / (case['id'] + '-prefix.json'))})
            checked.append({'id': case['id'], 'expected': expected, 'actual': result['status'],
                            'prompt_tokens': len(result.get('tokens', []))})
    finally:
        decoder.close()
    source = ROOT / 'official/local-compat-bundle/e03i-live-key-source'
    build = ROOT / 'official/local-compat-bundle/e03i-live-key-build'
    dependencies = [HERE / 'transport-canary.cpp', HERE / 'transport-canary.exe', HERE / 'build.cmd',
                    HERE / 'normalize.py', HERE / 'transport.py', HERE / 'check_transport.py',
                    source / 'tools/server/server-common.cpp', source / 'tools/server/server-common.h',
                    source / 'tools/server/server-context.cpp', source / 'common/chat.cpp',
                    source / 'common/chat.h', source / 'common/common.h', source / 'include/llama.h',
                    build / 'tools/server/server-context.dir/Release/server-common.obj',
                    build / 'common/Release/llama-common.lib', build / 'src/Release/llama.lib',
                    build / 'tools/mtmd/Release/mtmd.lib', build / 'ggml/src/Release/ggml.lib',
                    build / 'ggml/src/Release/ggml-base.lib', runtime_dir / 'llama-common.dll',
                    runtime_dir / 'llama.dll', runtime_dir / 'ggml.dll', runtime_dir / 'ggml-base.dll',
                    runtime_dir / 'mtmd.dll', directory / 'native-input.json',
                    directory / 'native.stdout.json', directory / 'native.stderr.txt']
    save(HERE / 'transport-cpu-receipt.json', {
        'kind': 'FULL_PINNED_NATIVE_TRANSPORT_CPU_CHECK', 'passed': True,
        'finished_at_utc': datetime.now(timezone.utc).isoformat(), 'vocab_only': True,
        'n_gpu_layers': 0, 'load_mtp': False, 'model_contexts': 0, 'generation_requests': 0,
        'server_started': False, 'native_version': native['version'],
        'native_process_seconds': native_seconds, 'wall_seconds': time.perf_counter() - began,
        'model': runtime['assets'][0], 'requests': rows, 'cases': checked, 'changes': changes,
        'native_inputs': [ref(path) for path in dependencies],
        'limitations': 'Pinned server-common object and native template/tokenizer with vocab-only metadata. Live HTTP/service, model generation and hosted fidelity remain unproven.',
        'quip': 'The whole instrument parses; its performance awaits the recital.'})
    print(json.dumps({'cases': len(checked), 'corrected_histories': len(rows),
                      'native_process_seconds': native_seconds, 'generation_requests': 0}))


if __name__ == '__main__':
    main()
