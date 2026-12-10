"""Wholly synthetic static-review contracts; no historical program executes."""
import unittest
from review import inline_scripts, recheck_relation, script_features


class ReviewContracts(unittest.TestCase):
    def test_printed_success_does_not_supply_assertion(self):
        facts = script_features("print('Success')")
        self.assertFalse(facts["nonzero_failure_enforcement_observed_in_ast"])

    def test_exception_caught_without_reraise_remains_weak_evidence(self):
        facts = script_features("try:\n    fictional()\nexcept Exception:\n    print('failed')")
        self.assertEqual(facts["except_handlers_without_raise_or_exit"], 1)

    def test_callable_assertion_is_distinct_from_printing(self):
        self.assertTrue(script_features("assert 1 == 2")["nonzero_failure_enforcement_observed_in_ast"])

    def test_disabled_function_predicate_is_not_reachable(self):
        facts = script_features("def unused():\n    assert False\n\nprint('Success')")
        self.assertEqual(facts["assertions"], 1)
        self.assertEqual(facts["assertions_reachable"], 0)
        self.assertEqual(facts["uncalled_top_level_functions"], 1)

    def test_called_function_predicate_is_reachable(self):
        facts = script_features("def used():\n    assert False\nused()")
        self.assertEqual(facts["assertions_reachable"], 1)

    def test_syntax_error_does_not_become_task_falsification(self):
        self.assertEqual(script_features("with invalid):")["parse_status"], "SYNTAX_ERROR")

    def test_actual_unicode_and_escape_text_have_different_identity(self):
        actual = script_features("from rich.fake import fake\nfake('\\u2603')")
        escaped = script_features("from rich.fake import fake\nfake('\\\\u2603')")
        a, b = actual["rich_call_string_arguments"][0], escaped["rich_call_string_arguments"][0]
        self.assertTrue(a["contains_non_ascii"])
        self.assertFalse(a["contains_literal_unicode_escape_text"])
        self.assertTrue(b["contains_literal_unicode_escape_text"])
        self.assertNotEqual(a["sha256"], b["sha256"])

    def test_surrogate_is_not_certified_ordinary_unicode(self):
        facts = script_features("from rich.fake import fake\nfake('\\ud800')")
        self.assertTrue(facts["rich_call_string_arguments"][0]["contains_surrogate_codepoint"])

    def test_conflicting_variable_bindings_remain_unknown(self):
        facts = script_features("from rich.fake import fake\nx = 'first'\nx = 'second'\nfake(x)")
        self.assertEqual(facts["ambiguous_string_variable_bindings"], 1)
        self.assertEqual(facts["rich_call_string_arguments"], [])

    def test_heredoc_is_parsed_without_execution(self):
        scripts, integrity = inline_scripts("cat <<EOF > synthetic.py\nassert False\nEOF\npython3 synthetic.py")
        self.assertEqual(integrity, "PARSED")
        self.assertEqual(scripts[0]["features"]["assertions"], 1)

    def test_malformed_shell_arguments_stay_explicit(self):
        self.assertEqual(inline_scripts("python3 -c 'broken")[1], "AMBIGUOUS_SHELL_ARGUMENTS")

    def test_budget_rejected_recheck_is_not_completed(self):
        events = [{"step_id": 1, "stage": "edit", "source_path_argument": True, "status": "ok"},
                  {"step_id": 2, "tool_name": "run_command", "is_python_or_test_invocation": True,
                   "budget_error": True, "exit_code": None}]
        result = recheck_relation(events)
        self.assertEqual(result["completed_python_or_test_rechecks"], [])
        self.assertEqual(result["rejected_or_timed_out_rechecks"], [2])
        self.assertIsNone(result["remaining_agent_budget_seconds"])

    def test_recheck_of_prior_edit_does_not_cover_final_successful_edit(self):
        events = [{"step_id": 1, "stage": "edit", "source_path_argument": True, "status": "ok"},
                  {"step_id": 2, "tool_name": "run_command", "is_python_or_test_invocation": True, "exit_code": 0},
                  {"step_id": 3, "stage": "edit", "source_path_argument": True, "status": "ok"},
                  {"step_id": 4, "stage": "edit", "source_path_argument": True, "status": "error"}]
        result = recheck_relation(events)
        self.assertEqual(result["last_successful_source_edit_step"], 3)
        self.assertEqual(result["completed_python_or_test_rechecks"], [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
