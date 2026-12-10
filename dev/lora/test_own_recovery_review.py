import copy
import unittest
from own_recovery_review import action_suffix_for_render, edit_outcome, exact_trace_prefix, first_recovery


def action(index, status, path='module.py'):
    return {'source': 'agent', 'message': ' recorded thought ', 'extra': {'event_type': 'thinking'},
            'tool_calls': [{'tool_call_id': f'call_{index}', 'function_name': 'edit_file',
                            'arguments': {'filepath': path, 'old_string': 'old', 'new_string': 'new'}}],
            'observation': {'content': '{"status":"' + status + '"}', 'extra': {'tool_name': 'edit_file'}}}


class OwnRecoveryTests(unittest.TestCase):
    def test_action_render_accepts_same_turn_continuation(self):
        prior = '<tool_response|>'
        header = '<|turn>model\n'
        action_text = '<|tool_call>call:edit_file{}<tool_call|><|tool_response>'
        self.assertEqual(action_suffix_for_render(prior, prior+action_text, header), action_text)
        self.assertEqual(action_suffix_for_render(prior, prior+header+action_text, header), action_text)
        with self.assertRaises(ValueError):
            action_suffix_for_render(prior, 'changed'+action_text, header)

    def test_preserves_context_masks_and_omits_future_result(self):
        trace = {'steps': [
            {'source': 'system', 'message': ' SYS ', 'extra': {'event_type': 'system_instruction'}},
            {'source': 'user', 'message': 'Time allowance: 10.4 minutes', 'extra': {'event_type': 'task_prompt'}},
            action(1, 'error'), action(2, 'ok'), action(3, 'ok')]}
        before = copy.deepcopy(trace)
        target, _ = first_recovery(trace)
        messages, mapping = exact_trace_prefix(trace, target)
        self.assertEqual(trace, before)
        self.assertEqual(messages[1]['content'], 'Time allowance: 10.4 minutes')
        self.assertEqual(messages[2]['reasoning_content'], ' recorded thought ')
        self.assertEqual([i for i,m in enumerate(messages) if m['train']], [4])
        self.assertEqual(len(messages), 5)
        self.assertEqual(mapping[-1]['trace_step_index'], 3)

    def test_same_path_first_recovery_only(self):
        trace = {'steps': [action(1, 'error'), action(2, 'ok', 'other.py'), action(3, 'ok'), action(4, 'ok')]}
        target, _ = first_recovery(trace)
        self.assertEqual(target['target_step_index'], 2)
        self.assertEqual(target['failure_step_indices'], [0])

    def test_unknown_response_is_not_success(self):
        self.assertEqual(edit_outcome('{"message":"Something happened"}'), 'unknown')
        self.assertEqual(edit_outcome('mandatory input parameters are not present'), 'error')

    def test_mismatched_result_and_multicall_rejected(self):
        trace = {'steps': [action(1, 'error'), action(2, 'ok')]}
        target, _ = first_recovery(trace)
        trace['steps'][0]['observation']['extra']['tool_name'] = 'read_file'
        with self.assertRaises(ValueError): exact_trace_prefix(trace, target)
        trace['steps'][0] = action(1, 'error')
        trace['steps'][0]['tool_calls'].append(copy.deepcopy(trace['steps'][0]['tool_calls'][0]))
        with self.assertRaises(ValueError): exact_trace_prefix(trace, target)


if __name__ == '__main__':
    unittest.main()
