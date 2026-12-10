"""Synthetic CPU checks of missing-measurement and threshold handling."""
import copy
import unittest
from review_timeout_fit import assess_rows

PROJECTION = {'hidden_task_count_assumption': 129, 'uncalibrated_overhead_minutes': 2,
              'startup_minutes': 8, 'maximum_projected_hours': 10.5}


class TimingReviewTests(unittest.TestCase):
    def row(self, iid='fixture_a', seconds=90):
        return {'instance_id': iid, 'duration_seconds': seconds, 'resolved': False, 'error': None}

    def test_missing_duplicate_unexpected_and_invalid_measurements_fail_closed(self):
        cases = [[], [self.row(), self.row()], [self.row('unexpected')],
                 [self.row(seconds=None)], [self.row(seconds=0)], [self.row(seconds=float('nan'))]]
        for rows in cases:
            with self.subTest(rows=rows):
                result = assess_rows(rows, ['fixture_a'], PROJECTION, 2.5)
                self.assertFalse(result['complete_timing_rows'])
                self.assertEqual(result['projections'], {})

    def test_comparison_uses_unrounded_hours(self):
        target = 10.5001
        minutes = (target * 60 - 8) / 129 - 2
        result = assess_rows([self.row(seconds=minutes * 60 / 2.5)], ['fixture_a'], PROJECTION, 2.5)
        self.assertEqual(round(result['projections']['observed_fit5']['projected_hours_unrounded'], 1), 10.5)
        self.assertFalse(result['projections']['observed_fit5']['arithmetic_gate_passes'])

    def test_four_minute_counterfactual_preserves_outcomes_and_input(self):
        rows = [self.row(seconds=190)]
        original = copy.deepcopy(rows)
        result = assess_rows(rows, ['fixture_a'], PROJECTION, 2.5)
        self.assertFalse(result['projections']['observed_fit5']['arithmetic_gate_passes'])
        self.assertEqual(result['projections']['counterfactual_fit4']['mean_hosted_equivalent_minutes'], 4)
        self.assertTrue(result['projections']['counterfactual_fit4']['counterfactual'])
        self.assertEqual(result['resolved_raw_returned'], 0)
        self.assertEqual(rows, original)

    def test_infrastructure_error_is_retained_and_requires_review(self):
        row = self.row()
        row['error'] = 'Sandbox execution error: synthetic failure'
        result = assess_rows([row], ['fixture_a'], PROJECTION, 2.5)
        self.assertEqual(result['infrastructure_error_rows'], ['fixture_a'])
        self.assertIn('INFRASTRUCTURE_REVIEW_REQUIRED', result['decision'])
        self.assertEqual(result['error_counts'][row['error']], 1)


if __name__ == '__main__':
    unittest.main()
