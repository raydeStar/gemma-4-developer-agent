import copy
import unittest
from colab_segments import combine, index, recover_interrupted_runtime


class ColabSegmentTests(unittest.TestCase):
    def setUp(self):
        self.first = [{'task': 'a', 'bundle': arm, 'resolved': arm == 'candidate'}
                      for arm in ('control', 'candidate')]
        self.second = [{'task': 'b', 'bundle': arm, 'resolved': False}
                       for arm in ('control', 'candidate')]

    def merge(self):
        return combine(self.first, self.second, ['a', 'b'], ['control', 'candidate'], ['b'], ['b'])

    def test_full_pair_merge_preserves_losses_and_source_rows(self):
        before = copy.deepcopy([self.first, self.second])
        rows = self.merge()
        self.assertEqual(len(rows), 4)
        self.assertEqual(sum(row['resolved'] for row in rows), 1)
        self.assertEqual([self.first, self.second], before)

    def test_completed_pair_cannot_be_repeated(self):
        self.second.extend(copy.deepcopy(self.first))
        with self.assertRaisesRegex(ValueError, 'repeats'):
            self.merge()

    def test_duplicate_rows_cannot_choose_preferred_outcome(self):
        self.first.append({**self.first[0], 'resolved': True})
        with self.assertRaisesRegex(ValueError, 'Duplicate'):
            self.merge()

    def test_one_missing_arm_is_incomplete(self):
        self.second.pop()
        with self.assertRaisesRegex(ValueError, 'Missing'):
            self.merge()

    def test_skipped_attempt_cannot_be_a_completed_failure(self):
        self.second[0]['skipped'] = 'bench time cap'
        with self.assertRaisesRegex(ValueError, 'Skipped'):
            self.merge()

    def test_interrupted_task_must_be_in_authorized_remainder(self):
        with self.assertRaisesRegex(ValueError, 'outside'):
            combine(self.first, self.second, ['a', 'b'], ['control', 'candidate'], ['b'], ['a'])

    def test_interrupted_parent_runtime_requires_matching_workers_and_startup(self):
        workers = [{'env': {'gpus': 'A100', 'package_versions': {'vllm': '0.19.1'},
                           'model_handle': 'model', 'model_config_sha256': 'abc'}}] * 2
        env, server = recover_interrupted_runtime(workers, 'vLLM ready in 213.5 s\n')
        self.assertEqual(server['startup_seconds'], 213.5)
        self.assertEqual(env['package_versions'], {'vllm': '0.19.1'})
        with self.assertRaisesRegex(ValueError, 'startup'):
            recover_interrupted_runtime(workers, 'download complete\n')
        changed = copy.deepcopy(workers)
        changed[1] = {'env': {**workers[1]['env'], 'model_config_sha256': 'changed'}}
        with self.assertRaisesRegex(ValueError, 'differs'):
            recover_interrupted_runtime(changed, 'vLLM ready in 213.5 s\n')


if __name__ == '__main__':
    unittest.main()
