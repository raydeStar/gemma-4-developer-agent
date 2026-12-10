import unittest
from read_paired import combine_missing_segments, paired


def row(task, resolved=False, outcome='FAIL', seconds=480):
    return dict(task=task, resolved=resolved, outcome=outcome, timeout=outcome == 'FAIL_TIMEOUT', wall_seconds=seconds, trace_counters=None)


class PairedTests(unittest.TestCase):
    def test_valid_timeout_is_never_replaced(self):
        with self.assertRaisesRegex(ValueError, 'already returned'):
            combine_missing_segments([{'rows': [row('a', outcome='FAIL_TIMEOUT')]}, {'rows': [row('a', True, 'PASS')]}])

    def test_partial_panel_cannot_pass_and_uses_identical_tasks(self):
        report = paired({'a': row('a'), 'b': row('b', True, 'PASS')}, {'a': row('a', True, 'PASS', 10)}, ['a', 'b'])
        self.assertEqual(report['control_31b']['resolved'], 0)
        self.assertEqual(report['wins'], 1)
        self.assertFalse(report['resolved_gate'])
        self.assertFalse(report['timing_gate'])

    def test_all_task_timing_keeps_timeout_cost(self):
        control = {'a': row('a', True, 'PASS', 60), 'b': row('b', outcome='FAIL_TIMEOUT', seconds=480)}
        candidate = {'a': row('a', True, 'PASS', 30), 'b': row('b', outcome='FAIL_TIMEOUT', seconds=480)}
        report = paired(control, candidate, ['a', 'b'])
        self.assertAlmostEqual(report['candidate_12b']['mean_task_minutes'], 4.25)
        self.assertFalse(report['timing_gate'])
        self.assertTrue(report['resolved_gate'])

    def test_missing_timing_blocks_timing_gate(self):
        report = paired({'a': row('a')}, {'a': row('a', seconds=None)}, ['a'])
        self.assertIsNone(report['mean_task_time_ratio_12b_over_31b'])
        self.assertFalse(report['timing_gate'])


if __name__ == '__main__':
    unittest.main()
