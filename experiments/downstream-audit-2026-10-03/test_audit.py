"""Wholly synthetic downstream audit controls; no repository task or model."""
import unittest

from audit import aggregates, observation, result_facts, summarize


def fixture(name="synthetic_a", outcome="FAIL", stratum="comparison_first_pass", native_extra=None, calls=None, patch=None):
    entry = {"run_id": name + "-run", "task_id": name, "qualified_outcome": outcome, "stratum": stratum,
             "trace_path": "synthetic/trace.json", "receipt_path": "synthetic/receipt.json", "metadata_path": "synthetic/metadata.json"}
    native = {"instance_id": name, "resolved": outcome == "PASS", "test_exit_code": 0 if outcome == "PASS" else 1,
              "error": None, "agent_patch_size": 10, "total_llm_calls": 1}
    native.update(native_extra or {})
    trace = {"steps": calls or []}
    return summarize(entry, trace, native, {"verifier_counts": {}}, patch)


def event(name, response=None, arguments=None, step_id=1):
    step = {"step_id": step_id, "tool_calls": [{"function_name": name, "arguments": arguments or {}}]}
    if response is not None:
        step["observation"] = {"content": response}
    return step


class AuditContracts(unittest.TestCase):
    def test_malformed_observation_remains_explicit(self):
        result, integrity = observation({"observation": {"content": "{broken"}})
        self.assertEqual(integrity, "NON_JSON")
        self.assertEqual(result_facts(result, integrity)["result_category"], "UNKNOWN")

    def test_missing_observation_is_not_success(self):
        row = fixture(calls=[event("read_file", arguments={"filepath": "toy.py"})])
        self.assertEqual(row["uncertainty"]["missing_observations"], 1)
        self.assertEqual(row["timeline"][0]["result_category"], "MISSING_OBSERVATION")

    def test_double_encoded_tool_envelope_is_unwrapped(self):
        result, integrity = observation({"observation": {"content": '{"result":"{\\"status\\":\\"ok\\",\\"exit_code\\":0}"}'}})
        self.assertEqual(result["exit_code"], 0)
        self.assertEqual(integrity, "PARSED")

    def test_truncated_read_is_retained_as_uncertainty(self):
        row = fixture(calls=[event("read_file", {"status": "ok", "is_truncated": True}, {"filepath": "toy.py"})])
        self.assertEqual(row["uncertainty"]["truncated_events"], 1)

    def test_malformed_arguments_are_not_repaired(self):
        step = event("read_file", {"status": "error"})
        step["tool_calls"][0]["arguments"] = "broken-json"
        row = fixture(calls=[step])
        self.assertEqual(row["uncertainty"]["ambiguous_arguments"], 1)

    def test_nonempty_submit_then_exception_and_empty_return(self):
        row = fixture(native_extra={"agent_patch_size": 0, "error": "Sandbox execution error: Tool 'imaginary' not found."},
                      calls=[event("submit_patch", {"status": "ok", "patch_size": 100}), event("imaginary", step_id=2)])
        self.assertTrue(row["patch_lost_after_submit"])
        self.assertEqual(row["primary_stage"], "SUBMITTED_PATCH_LOST")

    def test_exception_with_patch_returned_is_not_patch_loss(self):
        row = fixture(native_extra={"agent_patch_size": 100, "error": "Sandbox execution error"},
                      calls=[event("submit_patch", {"status": "ok", "patch_size": 100})])
        self.assertFalse(row["patch_lost_after_submit"])

    def test_zero_exit_without_assertions_does_not_prove_test_pass(self):
        row = fixture(calls=[event("run_command", {"status": "ok", "exit_code": 0, "stdout": "printed values"},
                                   {"command": "python repro.py"})])
        self.assertEqual(row["exit_zero_only_diagnostics"], 1)
        self.assertEqual(row["observed_test_passes"], 0)

    def test_observed_tests_pass_without_implying_task_resolution(self):
        row = fixture(calls=[event("run_command", {"status": "ok", "exit_code": 0, "stdout": "2 passed"},
                                   {"command": "pytest tests/test_toy.py"})])
        self.assertEqual(row["observed_test_passes"], 1)
        self.assertEqual(row["qualified_outcome"], "FAIL")

    def test_budget_failure_with_patch_stays_a_valid_failure(self):
        row = fixture(native_extra={"error": "Agent exceeded turns budget (40 turns)", "total_llm_calls": 40})
        self.assertTrue(row["budget_terminal"])
        self.assertTrue(row["root_call_limit_reached"])
        self.assertEqual(row["qualified_outcome"], "FAIL")

    def test_scratch_only_requires_preserved_patch_metadata(self):
        self.assertFalse(fixture()["scratch_only"])
        row = fixture(patch={"patch_present": True, "repository_source_file_count": 0, "scratch_candidate_count": 2})
        self.assertTrue(row["scratch_only"])

    def test_repeat_and_infrastructure_denominators_stay_separate(self):
        rows = [fixture(), fixture(stratum="comparison_selective_repeat"), fixture(name="synthetic_b", outcome="PASS"),
                fixture(name="synthetic_c", outcome="ERROR", stratum="invalid_infrastructure")]
        result = aggregates(rows)
        self.assertEqual(result["comparison_runs"], 3)
        self.assertEqual(result["distinct_tasks"], 2)
        self.assertEqual(result["outcomes"]["FAIL"]["runs"], 2)
        self.assertEqual(result["outcomes"]["FAIL"]["distinct_tasks"], 1)
        self.assertEqual(result["separate_strata"], {"invalid_infrastructure": 1})

    def test_absent_compaction_events_do_not_prove_zero_summary_calls(self):
        row = fixture()
        self.assertEqual(row["visible_compaction_events"], 0)
        self.assertTrue(row["uncertainty"]["summary_calls"].startswith("UNKNOWN"))

    def test_shared_observation_is_flagged(self):
        step = event("read_file", {"status": "ok"})
        step["tool_calls"].append({"function_name": "read_file", "arguments": {}})
        row = fixture(calls=[step])
        self.assertEqual(row["uncertainty"]["shared_observations"], 2)

    def test_contaminated_filename_payload_is_not_copied(self):
        row = fixture(calls=[event("write_file", {"status": "ok"}, {"filepath": "toy.py<tool>source payload"})])
        self.assertIsNone(row["timeline"][0]["target_path"])
        self.assertIsNotNone(row["timeline"][0]["target_path_hash"])

    def test_nested_command_error_retains_exit_and_diagnostic_counts(self):
        facts = result_facts({"status": "error", "error_type": "CommandError",
                              "details": {"exit_code": 1, "stdout": "2 failed, 3 passed", "stderr": ""}}, "PARSED")
        self.assertEqual(facts["exit_code"], 1)
        self.assertEqual(facts["test_counts"]["failed"], 2)
        self.assertEqual(facts["result_category"], "OBSERVED_ASSERTION_OR_TEST_FAILURE")

    def test_explicit_timeout_without_exit_is_retained(self):
        facts = result_facts({"status": "error", "error_type": "TimeoutExceeded"}, "PARSED")
        self.assertIsNone(facts["exit_code"])
        self.assertEqual(facts["result_category"], "TIMEOUT")

    def test_counter_mismatch_is_not_silently_normalized(self):
        row = fixture(native_extra={"total_llm_calls": 1}, calls=[{"step_id": 1, "llm_call_count": 2}])
        self.assertEqual(row["trace_llm_calls"], 2)
        self.assertFalse(row["trace_native_counts_agree"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
