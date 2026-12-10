"""Synthetic result checks; a broken verifier is not a failed model fix."""
import unittest

from dev.loop.structural_readout import classify, proven_agent_indent_failure, select_sanity_arm


class StructuralReadoutTests(unittest.TestCase):
    def malformed_agent_row(self):
        return {'resolved': False, 'test_exit_code': 4,
                'test_output_tail': 'ConftestImportFailure\nFile "/tmp/sandbox/workspace/src/toy.py", line 1\nIndentationError: unexpected indent',
                'patch': 'diff --git a/src/toy.py b/src/toy.py\n--- a/src/toy.py\n+++ b/src/toy.py\n@@ -1,3 +1,2 @@\n-class Toy:\n     def run(self):\n         return 1\n'}

    def test_applied_patch_proves_agent_caused_line_one_indentation(self):
        row = self.malformed_agent_row()
        self.assertEqual(proven_agent_indent_failure(row),
                         {'cause': 'agent_patch_leading_indentation', 'source_path': 'src/toy.py', 'line': 1})
        outcome, raw_import, raw_collection = classify(row)
        self.assertEqual(outcome, 'FAIL_AGENT_PATCH')
        self.assertTrue(raw_import)
        self.assertTrue(raw_collection)

    def test_agent_cause_needs_exact_path_line_and_complete_hunk(self):
        for change in (
            {'patch': ''},
            {'patch': self.malformed_agent_row()['patch'].replace('src/toy.py', 'src/other.py')},
            {'patch': self.malformed_agent_row()['patch'].replace('+1,2', '+1,3')},
            {'test_output_tail': self.malformed_agent_row()['test_output_tail'].replace('line 1', 'line 2')},
            {'patch': self.malformed_agent_row()['patch'].replace('     def run(self):', '+def run(self):').replace('-1,3', '-1,2')},
        ):
            row = dict(self.malformed_agent_row(), **change)
            with self.subTest(change=change):
                self.assertIsNone(proven_agent_indent_failure(row))
                self.assertEqual(classify(row)[0], 'UNSCOREABLE')

    def test_source_proof_does_not_override_independent_infrastructure_error(self):
        for change in ({'exception': 'Sandbox failed'}, {'error_message': 'Evaluation error: host failure'}, {'skipped': True}):
            row = dict(self.malformed_agent_row(), **change)
            self.assertIn(classify(row)[0], ('UNSCOREABLE', 'INCOMPLETE'))

    def test_assertion_failure_and_solver_timeout_remain_scoreable(self):
        for row, expected in [
            ({'resolved': True, 'test_exit_code': 0}, 'PASS'),
            ({'resolved': False, 'test_exit_code': 1}, 'FAIL'),
            ({'resolved': False, 'test_exit_code': -1,
              'error_message': 'Agent timeout'}, 'FAIL_TIMEOUT'),
        ]:
            with self.subTest(row=row):
                self.assertEqual(classify(row)[0], expected)

    def test_pytest_setup_collection_and_empty_suite_never_count_as_failures(self):
        for code in (2, 3, 4, 5):
            for resolved in (False, True):
                with self.subTest(code=code, resolved=resolved):
                    outcome, _, collection = classify({'resolved': resolved, 'test_exit_code': code})
                    self.assertEqual(outcome, 'UNSCOREABLE')
                    self.assertTrue(collection)

    def test_unproven_pass_and_infrastructure_fail_closed(self):
        for row in [
            {'resolved': True},
            {'resolved': True, 'test_exit_code': 1},
            {'resolved': True, 'test_exit_code': 0, 'error_message': 'Verifier error'},
            {'resolved': False, 'exception': 'Sandbox failed'},
            {'resolved': False, 'test_exit_code': 1, 'test_output_tail': 'ERROR collecting test_toy.py'},
        ]:
            with self.subTest(row=row):
                self.assertEqual(classify(row)[0], 'UNSCOREABLE')
        self.assertEqual(classify({'skipped': 'bench time cap'})[0], 'INCOMPLETE')

    def test_official_verifier_errors_are_not_model_failures(self):
        for error in ('Snapshot file not found: toy.tgz', 'Missing test specification',
                      'Failed to apply test_patch: toy', 'Evaluation error: toy'):
            with self.subTest(error=error):
                self.assertEqual(classify({'resolved': False, 'test_exit_code': -1,
                                           'error_message': error})[0], 'UNSCOREABLE')
        self.assertEqual(classify({'resolved': False, 'test_exit_code': -1,
                                   'error_message': 'Failed to apply agent patch: toy'})[0], 'FAIL')

    def test_model_server_connection_errors_are_unscoreable_even_after_test_failure(self):
        for code in (1, -1):
            for error in ('Sandbox execution error: litellm.InternalServerError: InternalServerError: OpenAIException - Connection error.',
                          'Sandbox execution error: litellm.APIConnectionError: unavailable'):
                with self.subTest(code=code, error=error):
                    self.assertEqual(classify({'resolved': False, 'test_exit_code': code,
                                               'error_message': error})[0], 'UNSCOREABLE')
        self.assertEqual(classify({'resolved': False, 'test_exit_code': 1,
                                   'error_message': 'Tool output: Connection error.'})[0], 'FAIL')

    def test_sanity_selection_requires_both_complete_arms(self):
        clean={'complete_scoreable':True,'timing_complete':True,'trace_coverage':12,
               'resolved':3,'timeouts':0,'total_wall_seconds':1200}
        arms={'v5a-guardplus':dict(clean),'v5b-g4edit':dict(clean)}
        self.assertEqual(select_sanity_arm(arms),'v5a-guardplus')
        arms['v5b-g4edit']['resolved']=4
        self.assertEqual(select_sanity_arm(arms),'v5b-g4edit')
        for change in ({'complete_scoreable':False},{'trace_coverage':11},{'timing_complete':False}):
            with self.subTest(change=change):
                broken={**arms,'v5a-guardplus':dict(clean,**change)}
                self.assertIsNone(select_sanity_arm(broken))


if __name__ == '__main__':
    unittest.main()
