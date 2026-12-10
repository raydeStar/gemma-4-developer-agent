"""CPU request-boundary checks: the chauffeur must not rewrite the passenger."""

import copy
import unittest

from e03_chat_adk_screen import chat_request


class ChatBoundaryTests(unittest.TestCase):
    def test_only_grammar_hook_differs_between_arms(self):
        original = {'messages': [{'role': 'user', 'content': 'unchanged\r\n'}],
                    'tools': [{'function': {'name': 'read_file', 'parameters': {}}}],
                    'temperature': .2, 'max_tokens': 2048}
        before = copy.deepcopy(original)
        control = chat_request(original, None, 17)
        candidate = chat_request(original, 'declared-key-grammar', 17)
        self.assertEqual(original, before)
        self.assertEqual(candidate.pop('e03_tool_grammar_override'), 'declared-key-grammar')
        self.assertEqual(candidate, control)
        self.assertEqual(candidate['messages'], original['messages'])
        self.assertEqual(candidate['tools'], original['tools'])

    def test_replay_settings_are_explicit_without_input_aliasing(self):
        original = {'messages': [], 'tools': []}
        body = chat_request(original, None, 29)
        self.assertEqual(body['seed'], 29)
        self.assertTrue(body['verbose'])
        self.assertTrue(body['return_tokens'])
        self.assertFalse(body['cache_prompt'])
        self.assertFalse(body['stream'])
        body['messages'].append('not the original history')
        self.assertEqual(original['messages'], [])


if __name__ == '__main__':
    unittest.main()
