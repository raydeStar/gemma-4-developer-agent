import copy
import unittest

from recovery_prefixes import complete_prefix, recovery_targets


def pair(name, path, status, number, train=True, reply_id=None):
    call_id = 'c' + str(number)
    return [{'role': 'assistant', 'train': train, 'content': '', 'tool_calls': [
        {'id': call_id, 'function': {'name': name, 'arguments': {'filepath': path}}}]},
        {'role': 'tool', 'tool_call_id': reply_id or call_id, 'content': {'status': status}}]


class CompletePrefixTests(unittest.TestCase):
    def example(self, body):
        return {'task': 'synthetic-task', 'run': 'synthetic-run', 'messages': [
            {'role': 'system', 'content': 'tools'}, {'role': 'user', 'content': 'issue'}] + body}

    def test_only_first_same_path_success_after_error_is_selected(self):
        ex = self.example(pair('edit_file', 'a.py', 'error', 1) + pair('edit_file', 'b.py', 'ok', 2)
                          + pair('edit_file', 'a.py', 'ok', 3) + pair('edit_file', 'a.py', 'ok', 4))
        targets = recovery_targets(ex)
        self.assertEqual([t['target_message_index'] for t in targets], [6])
        self.assertEqual(targets[0]['failure_message_indices'], [2])

    def test_repeated_errors_merge_into_one_target_with_reread_record(self):
        ex = self.example(pair('edit_file', 'a.py', 'error', 1) + pair('edit_file', 'a.py', 'error', 2)
                          + pair('read_file', 'a.py', 'ok', 3) + pair('edit_file', 'a.py', 'ok', 4))
        t = recovery_targets(ex)[0]
        self.assertEqual(t['failure_message_indices'], [2, 4])
        self.assertEqual(t['same_path_read_indices_after_first_failure'], [6])

    def test_complete_history_retained_and_future_result_excluded(self):
        ex = self.example(pair('edit_file', 'a.py', 'error', 1, train=False)
                          + pair('read_file', 'a.py', 'ok', 2) + pair('edit_file', 'a.py', 'ok', 3))
        before = copy.deepcopy(ex)
        t = recovery_targets(ex)[0]
        out = complete_prefix(ex, t)
        self.assertEqual(ex, before)
        self.assertEqual(len(out['messages']), t['target_message_index'] + 1)
        self.assertEqual([i for i,m in enumerate(out['messages']) if m['train']], [6])
        for actual, original in zip(out['messages'], ex['messages']):
            self.assertEqual({k:v for k,v in actual.items() if k != 'train'},
                             {k:v for k,v in original.items() if k != 'train'})
        self.assertEqual(out['messages'][-1]['role'], 'assistant')

    def test_unknown_or_mismatched_observation_does_not_establish_recovery(self):
        ex = self.example(pair('edit_file', 'a.py', 'error', 1)
                          + pair('edit_file', 'a.py', 'ok', 2, reply_id='wrong'))
        self.assertEqual(recovery_targets(ex), [])

    def test_masked_success_and_multi_call_are_not_silently_admitted(self):
        ex = self.example(pair('edit_file', 'a.py', 'error', 1)
                          + pair('edit_file', 'a.py', 'ok', 2, train=False))
        self.assertEqual(recovery_targets(ex), [])
        ex['messages'][2]['tool_calls'].append(copy.deepcopy(ex['messages'][2]['tool_calls'][0]))
        with self.assertRaises(ValueError):
            recovery_targets(ex)


if __name__ == '__main__':
    unittest.main()
