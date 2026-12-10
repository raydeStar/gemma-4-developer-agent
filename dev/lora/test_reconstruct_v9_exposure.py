import unittest
from reconstruct_v9_exposure import checkpoint_counts, expected_draws, rendered_header


class ExposureAccountingTests(unittest.TestCase):
    def test_checkpoint_excludes_pending_accumulation(self):
        draws = expected_draws(5, 2, 0, 3)
        self.assertEqual(checkpoint_counts(draws, 5), {
            'processed_draws': 5, 'optimizer_applied_draws': 3,
            'pending_gradient_draws': 2, 'optimizer_steps': 1})
        self.assertEqual(checkpoint_counts(draws, 10), {
            'processed_draws': 10, 'optimizer_applied_draws': 10,
            'pending_gradient_draws': 0, 'optimizer_steps': 4})
        self.assertEqual(sorted(d['row_index'] for d in draws[:5]), list(range(5)))
        self.assertEqual(sorted(d['row_index'] for d in draws[5:]), list(range(5)))

    def test_metadata_header_does_not_decode_invalid_body(self):
        line = b'{"task":"reserved","run":"r","n_tokens":20000,"input_ids": INVALID BODY'
        self.assertEqual(rendered_header(line), {'task': 'reserved', 'run': 'r', 'n_tokens': 20000})

    def test_unknown_header_layout_stops(self):
        with self.assertRaises(ValueError):
            rendered_header(b'{"task":"r","extra":"x","input_ids": []}')


if __name__ == '__main__':
    unittest.main()
