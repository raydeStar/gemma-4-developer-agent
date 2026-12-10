"""Pinned b11146 vocabulary-only grammar mask tests. No neural decode API."""

import ctypes as c
import json
import math
import os
from pathlib import Path
import sys

from e03_declared_key_grammar import declared_key_grammar
from e03_schema_render_probe import ROOT


class ModelParams(c.Structure):
    # Exact b11146 include/llama.h ABI. Do not carry this into another build.
    _fields_ = [('devices', c.c_void_p), ('tensor_buft_overrides', c.c_void_p),
        ('n_gpu_layers', c.c_int32), ('split_mode', c.c_int), ('load_mode', c.c_int),
        ('lazy_mode', c.c_int), ('main_gpu', c.c_int32), ('tensor_split', c.c_void_p),
        ('progress_callback', c.c_void_p), ('progress_callback_user_data', c.c_void_p),
        ('kv_overrides', c.c_void_p), ('vocab_only', c.c_bool), ('check_tensors', c.c_bool),
        ('use_extra_bufts', c.c_bool), ('no_host', c.c_bool), ('no_alloc', c.c_bool), ('load_mtp', c.c_bool)]


class TokenData(c.Structure):
    _fields_ = [('id', c.c_int32), ('logit', c.c_float), ('p', c.c_float)]


class TokenArray(c.Structure):
    _fields_ = [('data', c.POINTER(TokenData)), ('size', c.c_size_t),
                ('selected', c.c_int64), ('sorted', c.c_bool)]


class GrammarChecker:
    def __init__(self, model, directory):
        if c.sizeof(ModelParams) != 80 or c.sizeof(TokenData) != 12 or c.sizeof(TokenArray) != 32:
            raise RuntimeError('Pinned Win64 C ABI size mismatch')
        self.dll_directory = os.add_dll_directory(str(directory))
        self.lib = c.CDLL(str(directory / 'llama.dll'))
        signatures = {
            'llama_version': ([], c.c_char_p), 'llama_backend_init': ([], None),
            'llama_backend_free': ([], None), 'llama_model_default_params': ([], ModelParams),
            'llama_model_load_from_file': ([c.c_char_p, ModelParams], c.c_void_p),
            'llama_model_get_vocab': ([c.c_void_p], c.c_void_p), 'llama_model_free': ([c.c_void_p], None),
            'llama_tokenize': ([c.c_void_p, c.c_char_p, c.c_int32, c.POINTER(c.c_int32), c.c_int32, c.c_bool, c.c_bool], c.c_int32),
            'llama_vocab_eos': ([c.c_void_p], c.c_int32),
            'llama_sampler_init_grammar': ([c.c_void_p, c.c_char_p, c.c_char_p], c.c_void_p),
            'llama_sampler_apply': ([c.c_void_p, c.POINTER(TokenArray)], None),
            'llama_sampler_accept': ([c.c_void_p, c.c_int32], None),
            'llama_sampler_free': ([c.c_void_p], None)}
        for name, (args, result) in signatures.items():
            function = getattr(self.lib, name)
            function.argtypes = args
            function.restype = result
        self.version = self.lib.llama_version().decode('utf-8')
        self.lib.llama_backend_init()
        params = self.lib.llama_model_default_params()
        params.vocab_only = True
        params.n_gpu_layers = 0
        params.load_mtp = False
        self.model = self.lib.llama_model_load_from_file(str(model).encode('utf-8'), params)
        if not self.model:
            raise RuntimeError('Vocabulary-only load failed')
        self.vocab = self.lib.llama_model_get_vocab(self.model)

    def close(self):
        self.lib.llama_model_free(self.model)
        self.lib.llama_backend_free()
        self.dll_directory.close()

    def accepts(self, grammar, text, complete=True):
        sampler = self.lib.llama_sampler_init_grammar(self.vocab, grammar.encode('utf-8'), b'tool-call')
        if not sampler:
            raise RuntimeError('GBNF parse failed')
        try:
            raw = text.encode('utf-8')
            ids = (c.c_int32 * (len(raw) + 8))()
            count = self.lib.llama_tokenize(self.vocab, raw, len(raw), ids, len(ids), False, True)
            if count < 0:
                raise RuntimeError('Canary tokenization failed')
            tokens = list(ids[:count])
            if complete:
                tokens.append(self.lib.llama_vocab_eos(self.vocab))
            for index, token in enumerate(tokens):
                data = (TokenData * 1)(TokenData(token, 0.0, 1.0))
                candidates = TokenArray(data, 1, -1, False)
                self.lib.llama_sampler_apply(sampler, c.byref(candidates))
                if not math.isfinite(data[0].logit):
                    return {'allowed': False, 'blocked_token_index': index, 'blocked_token': token}
                self.lib.llama_sampler_accept(sampler, token)
            return {'allowed': True, 'checked_tokens': len(tokens)}
        finally:
            self.lib.llama_sampler_free(sampler)


def main():
    output = Path(sys.argv[1]).resolve()
    inputs = json.loads((output / 'canary-input.json').read_bytes())
    grammar = inputs['grammar']
    candidate = declared_key_grammar(grammar, inputs['request'])
    fixtures = (
        ('integer', 'read_file{filepath:<|"|>test.py<|"|>,start_line:164,end_line:180}', True, True, True),
        ('null', 'read_file{filepath:<|"|>test.py<|"|>,start_line:null,end_line:null}', True, True, True),
        ('empty', 'get_status{}', True, True, True),
        ('string-content', 'write_file{filepath:<|"|>test.py<|"|>,content:<|"|>start_line=164,{a-b:1}\r\n<|"|>}', True, True, True),
        ('nested-syntax-only', 'run_command{command:{a-b:1,path/to/file:<|"|>x<|"|>}}', True, True, True),
        ('equals-key-prefix', 'read_file{filepath:<|"|>test.py<|"|>,start_line=', False, True, False),
        ('undeclared-field', 'read_file{filepath:<|"|>test.py<|"|>,total_lines:499}', True, True, False),
        ('zero-arg-extra-field', 'get_status{junk:1}', True, True, False))
    checker = GrammarChecker(Path(inputs['model']), Path(inputs['directory']))
    receipt = {'neural_inference': False, 'vocab_only': True, 'version': checker.version, 'rows': []}
    try:
        for label, body, complete, original_expected, candidate_expected in fixtures:
            text = '<|tool_call>call:' + body + ('<tool_call|>' if complete else '')
            original_result = checker.accepts(grammar, text, complete)
            candidate_result = checker.accepts(candidate, text, complete)
            receipt['rows'].append({'label': label, 'complete': complete,
                'original': original_result, 'candidate': candidate_result,
                'passed': original_result['allowed'] == original_expected and candidate_result['allowed'] == candidate_expected})
        receipt['passed'] = all(row['passed'] for row in receipt['rows'])
        (output / 'canary-receipt.json').write_text(json.dumps(receipt, indent=2), encoding='utf-8')
        print(json.dumps(receipt, indent=2), flush=True)
    finally:
        checker.close()
    if not receipt['passed']:
        raise SystemExit('Grammar canary gate failed; the laboratory door stays shut.')


if __name__ == '__main__':
    main()
