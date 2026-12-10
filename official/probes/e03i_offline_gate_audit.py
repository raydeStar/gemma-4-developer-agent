"""Audit frozen E03i captures through the actual vocab-only C decoder; no inference."""

import ctypes as c
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import time

from audit_patch_quality import patch_entries
from e03_grammar_mask_canaries import ModelParams
from e03_prefix_fidelity import display_difference
from e03_schema_render_probe import ROOT, sha
from gguf_speed_trial import save

PARENT = ROOT / 'runs/e03i-live-task-20260926T043908534760Z'


def request_delta(incoming, outgoing, enabled):
    """Only the frozen diagnostic fields and candidate sampler hook may differ."""
    expected = dict(incoming, verbose=True, return_tokens=True)
    actual = dict(outgoing)
    override = actual.pop('e03_tool_grammar_override', None)
    return actual == expected and (bool(override) if enabled else override is None)


def forward_gate(rendered, pieces, decoded, tokens, raw, grammar):
    """Compare forward decoding, never reconstruct input from a cleaned display."""
    return {
        'pieces_match_untouched_template': pieces == '<bos>' + rendered,
        'actual_display_matches_c_decoder': decoded == raw['prompt'],
        'count_matches': len(tokens) == raw['tokens_evaluated'],
        'grammar_matches': grammar == raw['generation_settings']['grammar'],
    }


class VocabularyDecoder:
    """Pinned Win64 b11146 ABI, with no context, weights or llama_decode binding."""

    def __init__(self, model, directory):
        if c.sizeof(ModelParams) != 80:
            raise RuntimeError('Pinned model ABI differs')
        self.directory = __import__('os').add_dll_directory(str(directory))
        self.lib = c.CDLL(str(directory / 'llama.dll'))
        signatures = {
            'llama_version': ([], c.c_char_p),
            'llama_backend_init': ([], None), 'llama_backend_free': ([], None),
            'llama_model_default_params': ([], ModelParams),
            'llama_model_load_from_file': ([c.c_char_p, ModelParams], c.c_void_p),
            'llama_model_get_vocab': ([c.c_void_p], c.c_void_p),
            'llama_model_free': ([c.c_void_p], None),
            'llama_tokenize': ([c.c_void_p, c.c_char_p, c.c_int32,
                c.POINTER(c.c_int32), c.c_int32, c.c_bool, c.c_bool], c.c_int32),
            'llama_token_to_piece': ([c.c_void_p, c.c_int32, c.c_void_p,
                c.c_int32, c.c_int32, c.c_bool], c.c_int32),
            'llama_detokenize': ([c.c_void_p, c.POINTER(c.c_int32), c.c_int32,
                c.c_void_p, c.c_int32, c.c_bool, c.c_bool], c.c_int32),
        }
        for name, (arguments, result) in signatures.items():
            function = getattr(self.lib, name)
            function.argtypes, function.restype = arguments, result
        self.version = self.lib.llama_version().decode()
        self.lib.llama_backend_init()
        params = self.lib.llama_model_default_params()
        params.vocab_only, params.n_gpu_layers, params.load_mtp = True, 0, False
        self.model = self.lib.llama_model_load_from_file(str(model).encode(), params)
        if not self.model:
            self.lib.llama_backend_free()
            self.directory.close()
            raise RuntimeError('Vocabulary-only model load failed')
        self.vocab = self.lib.llama_model_get_vocab(self.model)

    def close(self):
        self.lib.llama_model_free(self.model)
        self.lib.llama_backend_free()
        self.directory.close()

    def tokenize(self, prompt):
        raw = prompt.encode()
        result = (c.c_int32 * (len(raw) + 16))()
        count = self.lib.llama_tokenize(self.vocab, raw, len(raw), result, len(result), True, True)
        if count < 0:
            raise RuntimeError('Vocabulary tokenization failed')
        return list(result[:count])

    def decode(self, tokens):
        ids = (c.c_int32 * len(tokens))(*tokens)
        buffer = c.create_string_buffer(max(4096, len(tokens) * 256))
        count = self.lib.llama_detokenize(self.vocab, ids, len(ids), buffer, len(buffer), False, True)
        if count < 0:
            raise RuntimeError('Vocabulary detokenization buffer insufficient')
        decoded = buffer.raw[:count].decode()
        pieces = []
        for token in tokens:
            count = self.lib.llama_token_to_piece(self.vocab, token, buffer, len(buffer), 0, True)
            if count < 0:
                raise RuntimeError('Vocabulary piece buffer insufficient')
            pieces.append(buffer.raw[:count])
        return b''.join(pieces).decode(), decoded


def main():
    began = time.monotonic()
    parent_manifest = json.loads((PARENT / 'manifest.json').read_bytes())
    parent_receipt = json.loads((PARENT / 'receipt.json').read_bytes())
    runs = [ROOT / 'runs' / item['run_name'] for item in parent_manifest['schedule'][:2]]
    manifest = json.loads((runs[0] / 'manifest.json').read_bytes())
    model = Path(manifest['command'][manifest['command'].index('-m') + 1])
    directory = Path(manifest['command'][0]).parent
    if sha(model) != manifest['artifact_sha256'][str(model)]:
        raise RuntimeError('Pinned model identity differs')
    if sha(directory / 'llama.dll') != manifest['artifact_sha256'][str(directory / 'llama.dll')]:
        raise RuntimeError('Pinned decoder DLL identity differs')
    output = ROOT / 'runs' / ('e03i-offline-gate-audit-' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'))
    output.mkdir()
    (output / Path(__file__).name).write_bytes(Path(__file__).read_bytes())
    receipt = {'status': 'offline-only', 'neural_inference': False, 'vocab_only': True,
        'parent_run': str(PARENT), 'parent_receipt_sha256': sha(PARENT / 'receipt.json'),
        'source_sha256': sha(Path(__file__)), 'model_sha256': sha(model),
        'decoder_sha256': sha(directory / 'llama.dll'),
        'frozen_sources_unchanged': all(sha(Path(path)) == digest for path, digest in parent_manifest['source_sha256'].items()),
        'frozen_pins_unchanged': all(sha(Path(path)) == digest for path, digest in parent_manifest['pinned_sha256'].items()),
        'third_run_not_admitted': not (ROOT / 'runs' / parent_manifest['schedule'][2]['run_name']).exists(),
        'parent_status': parent_receipt['status'], 'arms': []}
    decoder = VocabularyDecoder(model, directory)
    receipt['decoder_version'] = decoder.version
    cache = {}
    try:
        for run in runs:
            capture = run / 'http-capture'
            arm_receipt = json.loads((run / 'receipt.json').read_bytes())
            rows = []
            for path in sorted(capture.glob('*-meta.json')):
                meta = json.loads(path.read_bytes())
                if meta['path'] != '/v1/chat/completions':
                    continue
                label = path.name[:4]
                names = ('incoming.body', 'request.body', 'render.json', 'prompt-tokens.json', 'response.body', 'meta.json')
                hashes = {name: sha(capture / f'{label}-{name}') for name in names}
                incoming = json.loads((capture / f'{label}-incoming.body').read_bytes())
                outgoing = json.loads((capture / f'{label}-request.body').read_bytes())
                rendered = json.loads((capture / f'{label}-render.json').read_bytes())
                tokens = json.loads((capture / f'{label}-prompt-tokens.json').read_bytes())
                full = json.loads((capture / f'{label}-response.body').read_bytes())
                raw = full['__verbose']
                key = tuple(tokens)
                if key not in cache:
                    cache[key] = (*decoder.decode(tokens), decoder.tokenize(rendered['prompt']))
                pieces, decoded, retokenized = cache[key]
                grammar = outgoing.get('e03_tool_grammar_override', rendered['e03_native_params']['grammar'])
                gate = forward_gate(rendered['prompt'], pieces, decoded, tokens, raw, grammar)
                rows.append({'sequence': meta['sequence'], 'capture_sha256': hashes,
                    'request_delta_qualified': request_delta(incoming, outgoing, meta['constraint_enabled']),
                    'input_ids_reproduced': tokens == retokenized,
                    'actual_n_predict': raw['generation_settings']['n_predict'],
                    'request_max_completion_tokens': incoming.get('max_completion_tokens'),
                    'legacy_display_gate': display_difference(rendered['prompt'], raw['prompt']),
                    'forward_gate': gate, 'display_removed_bytes': len(pieces.encode()) - len(decoded.encode()),
                    'completion_tokens': full['usage']['completion_tokens'], 'stop_type': raw['stop_type'],
                    'captured_contract_error': meta.get('contract_error', False),
                    'argument_clean': meta['arguments']['clean'], 'forwarded_complete': meta['complete']})
            patch = run / 'smoke/patches/fastapi_14786.patch'
            entries = patch_entries(patch) if patch.is_file() and patch.stat().st_size else []
            receipt['arms'].append({'run': str(run), 'result': arm_receipt['wsl']['result'],
                'owned_elapsed_seconds': arm_receipt['elapsed_seconds'], 'rows': rows,
                'model_calls': len(rows), 'completion_tokens': sum(row['completion_tokens'] for row in rows),
                'contract_errors': sum(row['captured_contract_error'] for row in rows),
                'argument_errors': sum(not row['argument_clean'] for row in rows),
                'cap_hits': sum(row['stop_type'] == 'limit' for row in rows),
                'all_forward_gates_pass': all(all(row['forward_gate'].values()) for row in rows),
                'all_input_ids_reproduced': all(row['input_ids_reproduced'] for row in rows),
                'all_request_deltas_qualified': all(row['request_delta_qualified'] for row in rows),
                'all_output_caps_preserved': all(row['actual_n_predict'] == row['request_max_completion_tokens'] == 16384 for row in rows),
                'patch_paths': entries})
    finally:
        decoder.close()
    receipt['unique_prefixes_decoded'] = len(cache)
    receipt['elapsed_seconds'] = time.monotonic() - began
    receipt['passed'] = receipt['third_run_not_admitted'] and receipt['frozen_sources_unchanged'] and receipt['frozen_pins_unchanged'] and all(
        arm[key] for arm in receipt['arms'] for key in ('all_forward_gates_pass', 'all_input_ids_reproduced',
            'all_request_deltas_qualified', 'all_output_caps_preserved'))
    save(output / 'receipt.json', receipt)
    print('Offline decoder verdict: ' + str(output) + '; no neural candles were lit.', flush=True)
    print(json.dumps({key: value for key, value in receipt.items() if key != 'arms'}, indent=2), flush=True)
    print(json.dumps([{key: value for key, value in arm.items() if key != 'rows'} for arm in receipt['arms']], indent=2), flush=True)
    if not receipt['passed']:
        raise SystemExit('Offline gate explanation did not qualify')


if __name__ == '__main__':
    main()
