"""Synthetic checks for safety-cap accounting and long-request plumbing."""
import unittest
from common import HERE, read, throughput, guardrails, tags, paired

class PreparationTests(unittest.TestCase):
    def test_timers_and_infrastructure_never_count_as_throughput(self):
        rows = [{'status': 'PASS', 'resolved': True, 'termination_class': 'COMPLETED'},
                {'status': 'FAIL', 'resolved': False, 'termination_class': 'TURN_BUDGET'},
                {'status': 'FAIL', 'resolved': False, 'termination_class': 'NO_EXPLICIT_SUBMISSION'},
                {'status': 'PASS', 'resolved': True, 'termination_class': 'TIME_BUDGET'},
                {'status': 'ERROR', 'resolved': True, 'termination_class': 'COMPLETED'},
                {'status': 'PASS', 'resolved': True, 'termination_class': 'COMPLETED', 'adjudicated_label': 'VOID-TIMEOUT'},
                {'status': 'FAIL', 'resolved': False, 'termination_class': 'TOOL_BUDGET'}]
        result = throughput(rows, 1800)
        self.assertEqual(result['completed_episodes'], 3)
        self.assertEqual(result['completed_episodes_per_hour'], 6)
        self.assertEqual(result['resolved_episodes_per_hour'], 2)
        self.assertEqual(result['excluded_episodes'], 4)

    def test_config_has_one_hour_safety_cap_without_probe_tool_ceiling(self):
        cfg = read(HERE / 'config.json')
        self.assertEqual(cfg['evaluation'], {'timeout_seconds': 300, 'max_tool_calls': None,
            'max_time_minutes': 60, 'max_turns': 40})
        self.assertEqual(cfg['sampling']['thinking_budget'], 4096)
        self.assertEqual(cfg['sampling']['max_output_tokens'], 16384)
        self.assertEqual(cfg['disk_free_reserve_GiB'], 30)

    def test_zero_wall_rate_is_unknown(self):
        self.assertIsNone(throughput([], 0)['completed_episodes_per_hour'])

    def test_safety_cap_is_not_a_solver_loss_or_infrastructure_crash(self):
        cap = {'instance_id': 'synthetic', 'seed': 17, 'status': 'INCOMPLETE_SAFETY_CAP',
               'resolved': None, 'termination_class': 'TIME_BUDGET'}
        self.assertEqual(tags([cap, {**cap, 'seed': 29}], [17, 29])['synthetic'], 'UNKNOWN')
        self.assertEqual(paired([cap], [cap])['complete_pairs'], 0)
        self.assertEqual(guardrails([cap])['infrastructure_errors'], 0)
        self.assertEqual(guardrails([cap])['safety_cap_episodes'], 1)

if __name__ == '__main__':
    unittest.main()
