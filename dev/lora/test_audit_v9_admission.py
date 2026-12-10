"""Synthetic checks for audit boundaries that could otherwise hide data loss."""
import unittest
from audit_v9_admission import partition, separate_rendered, summarize, token_record, unique_index


class AdmissionAuditTests(unittest.TestCase):
    def record(self, task='one', ids=None, labels=None):
        ids = [1, 2, 3] if ids is None else ids
        labels = [-100, 2, 3] if labels is None else labels
        return dict(task=task, run='synthetic', input_ids=ids, labels=labels,
                    n_tokens=len(ids), assistant_tokens=sum(x != -100 for x in labels))

    def test_cap_keeps_exact_boundary_and_never_truncates(self):
        small = token_record(self.record())
        large = token_record(self.record('two', [1, 2, 3, 4], [-100, 2, 3, 4]))
        kept, skipped = partition([small, large], 3)
        self.assertEqual(kept, [small])
        self.assertEqual(skipped, [large])
        self.assertEqual(skipped[0]['n_tokens'], 4)

    def test_bad_labels_and_duplicate_identities_fail_closed(self):
        with self.assertRaisesRegex(ValueError, 'label differs'):
            token_record(self.record(labels=[-100, 99, 3]))
        with self.assertRaisesRegex(ValueError, 'duplicate'):
            unique_index([self.record(), self.record()])
        row = self.record()
        row['assistant_tokens'] = 9
        with self.assertRaisesRegex(ValueError, 'counter'):
            token_record(row)

    def test_causal_shift_does_not_count_first_position(self):
        row = token_record(self.record(labels=[1, -100, 3]))
        self.assertEqual(row['supervised_tokens'], 1)
        self.assertEqual(row['supervised_tokens_before_causal_shift'], 2)

    def test_token_mix_and_recovery_events_are_not_example_counts(self):
        a = token_record(self.record())
        b = token_record(self.record('two', [1, 2, 3, 4], [-100, 2, 3, 4]))
        meta = {(r['task'], r['run']): dict(source='own', engine='fixture', repo='fixture/repo',
                                           masked_failed_edits=3 if r['task'] == 'one' else 0)
                for r in (a, b)}
        result = summarize([a, b], meta)
        self.assertEqual(result['examples'], 2)
        self.assertEqual(result['supervised_tokens_after_causal_shift'], 5)
        self.assertEqual(result['recorded_edit_recovery_events'], 3)
        self.assertEqual(result['examples_with_recorded_edit_recovery'], 1)

    def test_reserved_history_uses_metadata_without_touching_token_arrays(self):
        reserved = dict(task='reserved', run='synthetic', n_tokens=17, assistant_tokens=2)
        # Deliberately no token arrays: a metadata review must not need them.
        good = self.record()
        allowed, blocked = separate_rendered([reserved, good], {('one', 'synthetic')},
                                             {('reserved', 'synthetic')})
        self.assertEqual(len(allowed), 1)
        self.assertEqual(blocked[('reserved', 'synthetic')]['n_tokens'], 17)
        with self.assertRaisesRegex(ValueError, 'not present'):
            separate_rendered([reserved], set(), set())


if __name__ == '__main__':
    unittest.main()
