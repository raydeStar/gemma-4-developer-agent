"""CPU evidence checks: small denominators shall not acquire false moustaches."""
import math
import unittest
from read_a_gates import complete_rows, outcome, projection, stats, unique


class GateEvidenceTests(unittest.TestCase):
    def test_duplicate_task_rejected(self):
        with self.assertRaisesRegex(ValueError, 'Duplicate'):
            unique([{'id': 'a'}, {'id': 'a'}], lambda row: row['id'])

    def test_missing_task_or_unknown_error_blocks_completeness(self):
        self.assertFalse(complete_rows({'a': {'resolved': True}}, ['a', 'b']))
        self.assertFalse(complete_rows({'a': {'resolved': False, 'error': 'server disconnected'}}, ['a']))

    def test_valid_solver_timeout_stays_failure(self):
        timeout = {'resolved': False, 'error': 'Agent exceeded session timeout (3.2 min)'}
        self.assertEqual(outcome(timeout), 'FAIL_TIMEOUT')
        self.assertTrue(complete_rows({'a': timeout}, ['a']))
        self.assertEqual(outcome({'resolved': False, 'error': 'Test process timeout'}), 'ERROR_REQUIRES_REVIEW')

    def test_skips_exceptions_and_ambiguous_success_are_not_passes(self):
        self.assertEqual(outcome({'skipped': 'cap'}), 'INCOMPLETE')
        self.assertEqual(outcome({'exception': 'connection failure'}), 'ERROR')
        self.assertEqual(outcome({'resolved': True, 'error': 'unclassified error'}), 'ERROR_REQUIRES_REVIEW')
        self.assertEqual(outcome({'resolved': None}), 'INCOMPLETE')

    def test_clean_turn_budget_is_failure_but_protocol_errors_still_block(self):
        turns = {'resolved': False, 'error': 'Agent exceeded turns budget (80 turns)'}
        self.assertEqual(outcome(turns), 'FAIL_TURN_BUDGET')
        self.assertTrue(complete_rows({'a': turns}, ['a']))
        self.assertEqual(outcome(dict(turns, resolved=True)), 'ERROR_REQUIRES_REVIEW')
        protocol = {'resolved': False, 'error': 'Sandbox execution error: Unterminated string starting at: line 1 column 57 (char 56)'}
        self.assertEqual(outcome(protocol), 'ERROR_REQUIRES_REVIEW')
        self.assertFalse(complete_rows({'a': turns, 'b': protocol}, ['a', 'b']))

    def test_error_classification_does_not_rewrite_evaluator_resolved_flag(self):
        row = {'resolved': True, 'error': 'needs adjudication'}
        self.assertEqual(stats([row])['resolved'], 1)
        self.assertEqual(stats([row])['unambiguous_passes'], 0)
        self.assertFalse(complete_rows({'a': row}, ['a']))

    def test_projection_matches_documented_formula_and_cap(self):
        rows = [{'duration_seconds': 120}, {'duration_seconds': 240}]
        self.assertAlmostEqual(projection(rows), (129 * (7.5 + 1) + 8) / 60)
        self.assertAlmostEqual(projection(rows, 7), (129 * (6 + 1) + 8) / 60)

    def test_invalid_duration_never_becomes_fast_result(self):
        for duration in (None, 0, -1, True, math.inf, math.nan):
            with self.subTest(duration=duration), self.assertRaises(ValueError):
                projection([{'duration_seconds': duration}])


if __name__ == '__main__':
    unittest.main()
