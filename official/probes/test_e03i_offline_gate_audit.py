"""CPU negative controls for offline forward decoding and frozen deltas."""

import unittest

from e03i_offline_gate_audit import forward_gate, request_delta


class OfflineGateTests(unittest.TestCase):
    def test_only_instrumentation_and_candidate_hook_may_change(self):
        incoming = {'messages': ['unchanged'], 'tools': ['unchanged'], 'max_completion_tokens': 16384}
        outgoing = dict(incoming, verbose=True, return_tokens=True)
        self.assertTrue(request_delta(incoming, outgoing, False))
        self.assertTrue(request_delta(incoming, dict(outgoing, e03_tool_grammar_override='grammar'), True))
        for change in ({'max_completion_tokens': 2048}, {'messages': []}, {'tools': []}, {'seed': 17}):
            self.assertFalse(request_delta(incoming, dict(outgoing, **change), False))
        self.assertFalse(request_delta(incoming, outgoing, True))

    def test_forward_decode_can_explain_apostrophe_display_without_mutating_input(self):
        rendered = "credentials: '  xxx'\r\n"
        pieces = '<bos>' + rendered
        decoded = "<bos>credentials:' xxx'\r\n"
        raw = {'prompt': decoded, 'tokens_evaluated': 5, 'generation_settings': {'grammar': 'pinned'}}
        self.assertTrue(all(forward_gate(rendered, pieces, decoded, [1] * 5, raw, 'pinned').values()))
        self.assertIn(" '  xxx'", rendered)
        self.assertEqual(raw['prompt'].count('\r'), 1)

    def test_real_prefix_count_and_grammar_mutations_are_not_excused(self):
        raw = {'prompt': '<bos>abc', 'tokens_evaluated': 2, 'generation_settings': {'grammar': 'pinned'}}
        self.assertFalse(all(forward_gate('abc', '<bos>abd', '<bos>abc', [1, 2], raw, 'pinned').values()))
        self.assertFalse(all(forward_gate('abc', '<bos>abc', '<bos>abd', [1, 2], raw, 'pinned').values()))
        self.assertFalse(all(forward_gate('abc', '<bos>abc', '<bos>abc', [1], raw, 'pinned').values()))
        self.assertFalse(all(forward_gate('abc', '<bos>abc', '<bos>abc', [1, 2], raw, 'changed').values()))


if __name__ == '__main__':
    unittest.main()
