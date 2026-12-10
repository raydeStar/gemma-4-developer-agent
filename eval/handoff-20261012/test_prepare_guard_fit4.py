"""CPU-only checks for the predeclared fallback; no candidate or service created."""
import copy
import unittest

from prepare_guard_fit4 import require_fallback, transform


class FallbackPreparationTests(unittest.TestCase):
    def setUp(self):
        self.timing = {'complete_timing_rows': True, 'scheduled': 54, 'returned': 54,
                       'distinct_returned': 54, 'missing': [], 'unexpected': [], 'duplicates': [],
                       'invalid_durations': [], 'infrastructure_error_rows': [], 'failed_groups': {},
                       'projections': {'observed_fit5': {'maximum_projected_hours': 10.5,
                                                       'projected_hours_unrounded': 10.5001,
                                                       'arithmetic_gate_passes': False},
                                       'counterfactual_fit4': {'arithmetic_gate_passes': True}}}

    def test_full_failed_fit5_allows_fallback(self):
        self.assertTrue(require_fallback(self.timing))
        self.timing['projections']['counterfactual_fit4']['arithmetic_gate_passes'] = False
        self.assertFalse(require_fallback(self.timing))

    def test_incomplete_or_infrastructure_evidence_blocks(self):
        for key, value in [('complete_timing_rows', False), ('returned', 53),
                           ('missing', ['task']), ('duplicates', ['task']),
                           ('infrastructure_error_rows', ['task']), ('failed_groups', {'repo': 132})]:
            timing = copy.deepcopy(self.timing)
            timing[key] = value
            with self.assertRaises(AssertionError):
                require_fallback(timing)

    def test_passing_fit5_does_not_trigger_fallback(self):
        self.timing['projections']['observed_fit5']['projected_hours_unrounded'] = 10.5
        self.timing['projections']['observed_fit5']['arithmetic_gate_passes'] = True
        with self.assertRaises(AssertionError):
            require_fallback(self.timing)

    def test_exact_transformation_preserves_line_endings_and_other_members(self):
        before = {'eval_config.yaml': b'evaluation:\r\n  max_time_minutes: 5\r\n  max_tool_calls: 28\r\n',
                  'prompts/system.md': b'Budget: 28 tool calls, 5 minutes\r\nAt most 28 tool calls and 5 minutes\r\n',
                  'agent.yaml': b'unchanged\r\n'}
        original = copy.deepcopy(before)
        after = transform(before)
        self.assertEqual(before, original)
        self.assertEqual(after['agent.yaml'], before['agent.yaml'])
        self.assertEqual(after['prompts/system.md'].count(b'\r\n'), 2)
        self.assertNotIn(b'5 minutes', after['prompts/system.md'])
        before['prompts/system.md'] += b'5 minutes'
        with self.assertRaises(AssertionError):
            transform(before)


if __name__ == '__main__':
    unittest.main()
