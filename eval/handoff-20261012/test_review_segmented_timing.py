"""CPU-only checks for accidental repeats, missing results, and runtime drift."""
import copy
import unittest

from review_segmented_timing import reconcile_segments, validate_runtime_subset


class SegmentedEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.manifest = {'completed_task_ids': ['done'], 'tasks': ['pvlib_1213', 'new'],
                         'authorized_replacement_task_ids': ['pvlib_1213'], 'first_attempt_task_ids': ['new']}
        self.original = [{'instance_id': 'done'}]
        self.continuation = [{'instance_id': 'pvlib_1213'}, {'instance_id': 'new'}]
        self.expected = ['done', 'pvlib_1213', 'new']

    def test_preserves_original_interruption_accounting(self):
        rows = reconcile_segments(self.original, self.continuation, self.manifest, self.expected)
        self.assertEqual([row['instance_id'] for row in rows], self.expected)
        self.assertEqual(self.original, [{'instance_id': 'done'}])

    def test_missing_or_duplicate_cannot_look_complete(self):
        for rows in [self.continuation[:1], self.continuation + self.continuation[:1],
                     self.continuation + self.original]:
            with self.assertRaises(AssertionError):
                reconcile_segments(self.original, rows, self.manifest, self.expected)

    def test_replacement_cannot_be_called_first_attempt(self):
        manifest = copy.deepcopy(self.manifest)
        manifest['first_attempt_task_ids'].append('pvlib_1213')
        with self.assertRaises(AssertionError):
            reconcile_segments(self.original, self.continuation, manifest, self.expected)

    def test_runtime_subset_only_ignores_capture_time(self):
        original = {'runtime_by_group': {'finished': 'a', 'pending': 'b'},
                    'runtime_identities': {'a': {'version': 1}, 'b': {'version': 2, 'captured_utc': 'old'}}}
        continuation = {'runtime_by_group': {'pending': 'b'},
                        'runtime_identities': {'b': {'version': 2, 'captured_utc': 'new'}}}
        manifest = {'preflight': {'runtime_by_group': {'pending': 'b'}}}
        validate_runtime_subset(original, continuation, manifest)
        continuation['runtime_identities']['b']['version'] = 3
        with self.assertRaises(AssertionError):
            validate_runtime_subset(original, continuation, manifest)


if __name__ == '__main__':
    unittest.main()
