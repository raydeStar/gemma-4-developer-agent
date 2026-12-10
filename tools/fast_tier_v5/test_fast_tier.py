"""CPU checks for evidence accounting, pair joining and calibration safety."""
import json
import tempfile
import unittest
from pathlib import Path

from common import calibration, CALIBRATION_FIELDS, mcnemar, paired, tags, trace_metrics, solver_termination
from common import validate_solver_receipt, qualification_error_cause
from amended import classify_controls, qualification_summary, error_summary


def row(task, seed, solved, status=None):
    return {'instance_id': task, 'seed': seed, 'resolved': solved,
            'status': status or ('PASS' if solved else 'FAIL')}


class StatisticsTests(unittest.TestCase):
    def test_classification_guard_catches_old_bug_and_unexpected_success(self):
        correct = {'status': 'SOLVER_RETURNED', 'error': 'Agent exceeded tool call budget (10 calls)'}
        self.assertEqual(validate_solver_receipt(correct), 'TOOL_BUDGET')
        with self.assertRaisesRegex(RuntimeError, 'RUNNER_CLASSIFICATION_ERROR'):
            validate_solver_receipt({**correct, 'status': 'ERROR'})
        with self.assertRaisesRegex(RuntimeError, 'RUNNER_CLASSIFICATION_ERROR'):
            validate_solver_receipt({'status': 'SOLVER_RETURNED', 'error': 'Sandbox execution error: disconnected'})

    def test_dominant_error_cause_has_proposal_and_separate_denominators(self):
        receipt = {'status': 'ERROR', 'missing_required_count': 8}
        rows = [{'repo': 'a', 'instance_id': 'one', 'qualification': 'CONTROL_ERROR',
                 'conditions': {'gold': receipt, 'empty': receipt}},
                {'repo': 'b', 'instance_id': 'two', 'qualification': 'PREPARATION_ERROR',
                 'preparation_error': {'error_type': 'ImageNotFound'}, 'conditions': {}}]
        result = error_summary(rows)
        self.assertEqual(result['error_tasks_total'], 2)
        self.assertEqual(result['error_events_total'], 3)
        self.assertEqual(result['dominant_cause_proposed_fixes'][0]['status'], 'PROPOSED_NOT_APPLIED')
        self.assertEqual(result['dominant_cause_proposed_fixes'][0]['events'], 2)
        self.assertEqual(qualification_error_cause({'error_type': 'ImageNotFound'}, True), 'IMAGE_NOT_FOUND')

    def test_normal_budget_terminations_remain_gradeable(self):
        # Exact stopped-run error, with no inference or task source needed.
        self.assertEqual(solver_termination('Agent exceeded tool call budget (10 calls)'), 'TOOL_BUDGET')
        self.assertEqual(solver_termination('Agent exceeded session timeout (1 min)'), 'TIME_BUDGET')
        self.assertEqual(solver_termination('Agent exceeded turns budget (50 turns)'), 'TURN_BUDGET')
        self.assertEqual(solver_termination('Agent completed execution without calling submit_patch.'), 'NO_EXPLICIT_SUBMISSION')
        self.assertEqual(solver_termination(None), 'COMPLETED')

    def test_transport_and_kernel_errors_are_not_budget_exhaustion(self):
        self.assertEqual(solver_termination('Sandbox execution error: CUDA failure'), 'PLUMBING_ERROR')
        self.assertEqual(solver_termination('Sandbox execution error: Agent exceeded tool call budget (10 calls)'), 'PLUMBING_ERROR')
        self.assertEqual(solver_termination('Agent exceeded tool call budget (10 calls)\nconnection failed'), 'PLUMBING_ERROR')

    def test_qualification_requires_test_roles_and_identities(self):
        gold = {'status': 'PASS', 'missing_required_count': 0,
                'required_f2p_statuses': ['PASSED'], 'required_p2p_statuses': ['PASSED']}
        empty = {'status': 'FAIL', 'missing_required_count': 0,
                 'required_f2p_statuses': ['FAILED'], 'required_p2p_statuses': ['PASSED']}
        self.assertEqual(classify_controls({'gold': gold, 'empty': empty}), 'QUALIFIED')
        self.assertEqual(classify_controls({'gold': gold, 'empty': {**empty, 'missing_required_count': 1}}),
                         'IDENTITY_OR_ROLE_MISMATCH')
        self.assertEqual(classify_controls({'gold': gold, 'empty': {'status': 'ERROR'}}), 'CONTROL_ERROR')

    def test_qualification_counts_keep_errors_separate(self):
        rows = [{'repo': 'a', 'qualification': 'QUALIFIED', 'validation_eligible': True,
                 'conditions': {'gold': {}, 'empty': {}}},
                {'repo': 'b', 'qualification': 'CONTROL_ERROR', 'validation_eligible': False,
                 'conditions': {'gold': {}, 'empty': {}}}]
        result = qualification_summary(rows)
        self.assertEqual(result['completed_controls'], 4)
        self.assertEqual(result['qualified_count'], 1)
        self.assertEqual(result['per_repo']['b']['classifications'], {'CONTROL_ERROR': 1})

    def test_exact_mcnemar(self):
        self.assertEqual(mcnemar(0, 0), 1)
        self.assertEqual(mcnemar(0, 5), 0.0625)
        self.assertEqual(mcnemar(5, 0), 0.0625)
        self.assertEqual(mcnemar(3, 3), 1)

    def test_pair_by_seed_and_preserve_infrastructure(self):
        baseline = [row('a', 17, True), row('a', 29, False), row('b', 17, None, 'ERROR')]
        variant = [row('a', 29, True), row('b', 17, False), row('a', 17, True)]
        result = paired(baseline, variant)
        self.assertEqual(result['complete_pairs'], 2)
        self.assertEqual(result['paired_delta'], 0.5)
        self.assertEqual(result['variant_only'], 1)
        self.assertEqual(len(result['unpaired']), 1)

    def test_duplicate_pair_is_plumbing_error(self):
        with self.assertRaisesRegex(ValueError, 'DUPLICATE_TASK_SEED'):
            paired([row('a', 17, True)] * 2, [])

    def test_two_seed_tags_require_both_observations(self):
        rows = [row('a', 17, True), row('a', 29, True), row('b', 17, False), row('b', 29, False),
                row('c', 17, True), row('c', 29, False), row('d', 17, True), row('e', 17, True), row('e', 29, None, 'ERROR')]
        self.assertEqual(tags(rows, [17, 29]), {'a': 'ALWAYS', 'b': 'NEVER', 'c': 'SOMETIMES', 'd': 'UNKNOWN', 'e': 'UNKNOWN'})

    def test_atif_metrics_and_submit_success(self):
        trace = {'steps': [{'source': 'agent', 'tool_calls': [
            {'function_name': 'edit_file', 'arguments': {'filepath': 'x', 'new_string': 'old_string=x'}}],
            'observation': {'content': '{"status":"error"}', 'extra': {'tool_name': 'edit_file'}}},
            {'source': 'agent', 'tool_calls': [{'function_name': 'submit_patch', 'arguments': {}}],
            'observation': {'content': '{"status":"ok","patch_size":15}', 'extra': {'tool_name': 'submit_patch'}}}]}
        self.assertEqual(trace_metrics(trace), {'tool_calls': 2, 'invalid_calls': 1, 'turns': 2, 'submitted': True})

    def test_calibration_appends_once_without_upload(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'calibration.csv'
            calibration(path)
            entry = dict.fromkeys(CALIBRATION_FIELDS, '')
            entry.update(variant='synthetic', date='2026-10-06', kaggle_submission_id='offline-fixture')
            calibration(path, entry)
            self.assertEqual(len(path.read_text().splitlines()), 2)
            with self.assertRaisesRegex(ValueError, 'SUBMISSION_ALREADY_LOGGED'):
                calibration(path, entry)


if __name__ == '__main__':
    unittest.main()
