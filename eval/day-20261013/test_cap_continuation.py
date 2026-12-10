import copy
import unittest
from continue_colab_cap import pending_pairs


class CapContinuationTests(unittest.TestCase):
    def setUp(self):
        self.summary = {'finished': 1, 'groups': {'done': {'returncode': 0}}, 'runs': [
            {'task': 'a', 'bundle': 'control', 'resolved': False},
            {'task': 'a', 'bundle': 'candidate', 'resolved': True},
            {'task': 'b', 'bundle': 'control', 'skipped': 'bench time cap'},
            {'task': 'b', 'bundle': 'candidate', 'skipped': 'bench time cap'}]}

    def pending(self, summary):
        return pending_pairs(summary, ['a', 'b'], ['control', 'candidate'])

    def test_keeps_both_completed_outcomes_and_only_selects_unstarted_pair(self):
        saved = copy.deepcopy(self.summary)
        self.assertEqual(self.pending(self.summary), ['b'])
        self.assertEqual(self.summary, saved)

    def test_partial_pair_cannot_be_repeated(self):
        self.summary['runs'][-1] = {'task': 'b', 'bundle': 'candidate', 'resolved': False}
        with self.assertRaises(ValueError):
            self.pending(self.summary)

    def test_duplicate_and_missing_rows_reject(self):
        self.summary['runs'][-1] = self.summary['runs'][0]
        with self.assertRaises(ValueError):
            self.pending(self.summary)

    def test_infrastructure_failure_is_not_retried(self):
        self.summary['runs'][0]['exception'] = 'worker died'
        with self.assertRaises(ValueError):
            self.pending(self.summary)

    def test_ordinary_timeout_is_preserved(self):
        self.summary['runs'][0]['error_message'] = 'Agent exceeded session timeout'
        self.assertEqual(self.pending(self.summary), ['b'])


if __name__ == '__main__':
    unittest.main()
