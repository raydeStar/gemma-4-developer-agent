"""Pinned vocabulary-only forward decoding for live diagnostic prompt checks."""

import ctypes as c

from e03i_offline_gate_audit import VocabularyDecoder


class ForwardDecoder(VocabularyDecoder):
    def decode(self, tokens):
        ids = (c.c_int32 * len(tokens))(*tokens)
        buffer = c.create_string_buffer(max(4096, len(tokens) * 128))
        count = self.lib.llama_detokenize(self.vocab, ids, len(ids), buffer, len(buffer), False, True)
        if count < 0:
            buffer = c.create_string_buffer(-count)
            count = self.lib.llama_detokenize(self.vocab, ids, len(ids), buffer, len(buffer), False, True)
        if count < 0:
            raise ValueError('Forward decode failed')
        decoded = c.string_at(buffer, count).decode('utf-8')
        # Read only each piece's bytes; copying megabytes per token is poor butlery.
        piece_buffer = c.create_string_buffer(256)
        pieces = []
        for token in tokens:
            count = self.lib.llama_token_to_piece(self.vocab, token, piece_buffer, len(piece_buffer), 0, True)
            if count < 0:
                piece_buffer = c.create_string_buffer(-count)
                count = self.lib.llama_token_to_piece(self.vocab, token, piece_buffer, len(piece_buffer), 0, True)
            if count < 0:
                raise ValueError('Token piece decode failed')
            pieces.append(c.string_at(piece_buffer, count))
        return b''.join(pieces).decode('utf-8'), decoded


def prepare_prefix(decoder, rendered, tokens):
    if not tokens or decoder.tokenize(rendered) != tokens:
        raise ValueError('Independent input token IDs differ')
    pieces, displayed = decoder.decode(tokens)
    if pieces != '<bos>' + rendered:
        raise ValueError('Forward pieces differ from untouched template')
    return {'pieces_match_untouched_template': True, 'input_ids_match': True,
            'expected_display': displayed, 'expected_count': len(tokens)}


def response_gate(prefix, raw, grammar):
    return {'pieces_match_untouched_template': prefix['pieces_match_untouched_template'],
            'input_ids_match': prefix['input_ids_match'],
            'forward_display_matches': prefix['expected_display'] == raw['prompt'],
            'count_matches': prefix['expected_count'] == raw['tokens_evaluated'],
            'grammar_matches': grammar == raw['generation_settings']['grammar']}
