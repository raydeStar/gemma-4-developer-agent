"""Synthetic checks of evidence interpretation, without model or task execution."""
import unittest
from read_v9_comparison import generation_usage, outcome, paired, schedule


class EvidenceTests(unittest.TestCase):
    def test_schedule_preserves_missing_and_rejects_duplicates(self):
        row = {"bundle": "base", "task": "fixture_1"}
        records = schedule({"runs": [row]}, ["fixture_1"], ["base", "v9"])
        self.assertIsNone(records[1][2])
        with self.assertRaises(ValueError):
            schedule({"runs": [row, row]}, ["fixture_1"], ["base", "v9"])
        with self.assertRaises(ValueError):
            schedule({"runs": [{"bundle": "base", "task": "unexpected"}]}, ["fixture_1"], ["base", "v9"])

    def test_aggregated_usage_does_not_become_one_long_generation(self):
        trace = {"steps": [{"metrics": {"completion_tokens": 3000}, "llm_call_count": 2}],
                 "final_metrics": {"total_completion_tokens": 3000}}
        usage = generation_usage(trace, 2)
        self.assertEqual(usage["metric_records_ge_2000"], 0)
        self.assertEqual(usage["ambiguous_metric_steps"], [0])
        self.assertFalse(usage["usage_record_count_consistent_with_calls"])

    def test_usage_requires_calls_and_final_total_to_reconcile(self):
        trace = {"steps": [{"metrics": {"completion_tokens": 2000}, "llm_call_count": 1}],
                 "final_metrics": {"total_completion_tokens": 2000}}
        self.assertTrue(generation_usage(trace, 1)["usage_record_count_consistent_with_calls"])
        self.assertEqual(generation_usage(trace, 1)["metric_records_ge_2000"], 1)
        self.assertFalse(generation_usage(trace, 2)["usage_record_count_consistent_with_calls"])
        trace["final_metrics"]["total_completion_tokens"] = 2100
        self.assertFalse(generation_usage(trace, 1)["usage_record_count_consistent_with_calls"])

    def test_default_count_on_final_record_is_not_an_extra_generation(self):
        trace = {"steps": [{"source": "agent", "metrics": {"completion_tokens": 50}, "llm_call_count": 1},
                           {"source": "agent", "metrics": None, "llm_call_count": 1, "extra": {"event_type": "final"}}],
                 "final_metrics": {"total_completion_tokens": 50}}
        usage = generation_usage(trace, 1)
        self.assertEqual(usage["usage_records"], 1)
        self.assertEqual(usage["agent_steps_without_usage"], [1])
        self.assertTrue(usage["usage_record_count_consistent_with_calls"])

    def test_cross_event_tool_usage_is_not_one_proven_generation(self):
        trace = {"steps": [{"metrics": {"completion_tokens": 3000}, "llm_call_count": 1,
                            "extra": {"timestamp": 1}, "tool_calls": [{"extra": {"timestamp": 2, "usage": {"completion_tokens": 1000}}}]}],
                 "final_metrics": {"total_completion_tokens": 3000}}
        usage = generation_usage(trace, 1)
        self.assertEqual(usage["cross_event_merged_steps"], [0])
        self.assertFalse(usage["usage_record_count_consistent_with_calls"])

    def test_infrastructure_is_not_a_solver_loss(self):
        self.assertEqual(outcome({"resolved": False, "error_message": "Agent exceeded session timeout (8 min)"}), "FAIL_TIMEOUT")
        self.assertEqual(outcome({"resolved": False, "exception": "server disappeared"}), "ERROR")
        self.assertEqual(outcome({"resolved": True, "test_exit_code": -1}), "UNVERIFIED")
        rows = [{"task": "fixture_1", "bundle": "base", "outcome": "ERROR"},
                {"task": "fixture_1", "bundle": "v9", "outcome": "PASS"}]
        result = paired(rows, ["fixture_1"], ["base", "v9"])
        self.assertEqual(result["wins"], [])
        self.assertEqual(result["ineligible"], ["fixture_1"])


if __name__ == "__main__":
    unittest.main()
