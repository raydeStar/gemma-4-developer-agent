"""The actual response, including thoughts, receives loss; prior context does not."""
from copy import deepcopy
import unittest
from render_sft import render_wire_example

TOOLS = [{'type': 'function', 'function': {'name': 'toy'}}]
EXAMPLE = {'task': 'toy_1', 'run': '1', 'call_index': 2, 'thought_loss': True,
           'request_sha256': 'request', 'response_sha256': 'response', 'request_tools': TOOLS,
           'prompt_token_ids': [1, 2, 3], 'completion_token_ids': [4, 5]}


class WireRenderTests(unittest.TestCase):
    def test_exact_tokens_and_current_response_loss(self):
        row = render_wire_example(EXAMPLE, TOOLS)
        self.assertEqual(row['input_ids'], [1, 2, 3, 4, 5])
        self.assertEqual(row['labels'], [-100, -100, -100, 4, 5])
        self.assertEqual(row['assistant_tokens'], 2)

    def test_toolless_compaction_retains_its_observed_context(self):
        example = deepcopy(EXAMPLE); example['request_tools'] = []
        self.assertEqual(render_wire_example(example, TOOLS)['input_ids'], [1, 2, 3, 4, 5])

    def test_mismatched_tools_missing_tokens_and_disabled_thought_loss_rejected(self):
        for key, value in [('request_tools', [{'different': True}]), ('completion_token_ids', []),
                           ('prompt_token_ids', [True]), ('thought_loss', False)]:
            example = deepcopy(EXAMPLE); example[key] = value
            with self.assertRaises(ValueError):
                render_wire_example(example, TOOLS)


if __name__ == '__main__':
    unittest.main()
