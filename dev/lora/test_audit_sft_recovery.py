import unittest
from audit_sft_recovery import empty_search, events, simple_search, transition_counts


class RecoveryAuditTests(unittest.TestCase):
    def event(self, command, identity, observation=None, train=True):
        return dict(name='run_command', arguments={'command': command}, identity=identity,
                    observation={'exit_code': 1, 'stdout': '', 'stderr': ''} if observation is None else observation,
                    train_flag_enabled=train)

    def test_search_subset_excludes_pipelines_and_quoted_mentions(self):
        self.assertTrue(simple_search("grep -Rn 'word' package"))
        self.assertTrue(simple_search("/usr/bin/rg 'word' package"))
        for cmd in ("echo grep", "grep word package | head", "cd src && rg word", "rg $(echo word)",
                    "grep word package\nrg other package"):
            self.assertFalse(simple_search(cmd))

    def test_no_match_is_distinct_from_command_errors_or_unknown_output(self):
        self.assertTrue(empty_search(self.event('rg word src', 'a')))
        for obs in ({'exit_code': 2, 'stdout': '', 'stderr': 'bad option'},
                    {'exit_code': 1}, {'exit_code': 1, 'stdout': 'found text', 'stderr': ''}):
            self.assertFalse(empty_search(self.event('rg word src', 'a', obs)))

    def test_identical_retry_changed_action_and_final_event_are_separate(self):
        counts = transition_counts([self.event('rg word src', 'a'), self.event('rg word src', 'a'),
                                    self.event('rg other src', 'b')])
        self.assertEqual(counts['empty_search_next_action_identical'], 1)
        self.assertEqual(counts['empty_search_next_action_changed'], 1)
        self.assertEqual(counts['empty_search_without_next_tool_call'], 1)

    def test_mismatched_tool_reply_does_not_become_an_observation(self):
        messages = [{'role': 'assistant', 'tool_calls': [{'id': 'one', 'function': {
                    'name': 'run_command', 'arguments': {'command': 'rg word src'}}}]},
                    {'role': 'tool', 'tool_call_id': 'other', 'content': '{"exit_code":1,"stdout":"","stderr":""}'}]
        converted, ambiguous = events(messages)
        self.assertEqual(ambiguous, 0)
        self.assertIsNone(converted[0]['observation'])
        self.assertFalse(empty_search(converted[0]))


if __name__ == '__main__':
    unittest.main()
