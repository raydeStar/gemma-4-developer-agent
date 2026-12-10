"""CPU checks for evidence accounting, pair joining and calibration safety."""
import json
import tempfile
import unittest
from pathlib import Path

from common import calibration, CALIBRATION_FIELDS, mcnemar, paired, tags, trace_metrics


def row(task, seed, solved, status=None):
    return {'instance_id': task, 'seed': seed, 'resolved': solved,
            'status': status or ('PASS' if solved else 'FAIL')}


class StatisticsTests(unittest.TestCase):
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
