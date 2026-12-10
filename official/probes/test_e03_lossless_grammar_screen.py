import unittest

from e03_lossless_grammar_screen import prefix_gate, native_request


class LosslessGateTests(unittest.TestCase):
    def test_display_is_not_reencoded_for_native_input(self):
        ids = [1, 10, 20, 30]
        original = 'grep "x" .\r\n'
        displayed = '<bos>grep "x".\r\n'
        gate = prefix_gate(original, displayed, ids, 4)
        self.assertTrue(gate['qualified'])
        body = native_request({'grammar': 'g'}, ids, [], 17, True)
        self.assertEqual(body['prompt'], ids)
        self.assertIsNot(body['prompt'], ids)

    def test_count_mismatch_fails_closed(self):
        self.assertFalse(prefix_gate('a .', '<bos>a.', [1, 2], 3)['qualified'])

    def test_unexplained_display_change_fails_closed(self):
        self.assertFalse(prefix_gate('a .', '<bos>b.', [1, 2], 2)['qualified'])


if __name__ == '__main__':
    unittest.main()
