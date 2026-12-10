"""Synthetic metadata checks; no benchmark, network, or GPU work."""
import copy
import json
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

import read_locate_guard_comparison as reader


class ReadoutTests(unittest.TestCase):
    def test_duplicate_results_cannot_silently_replace_an_outcome(self):
        source = Mock()
        source.relative_to.return_value = Path('synthetic/task_results.jsonl')
        source.read_text.return_value = '\n'.join(json.dumps(row) for row in [
            {'instance_id': 'task_1', 'resolved': False},
            {'instance_id': 'task_1', 'resolved': True},
        ])
        directory = Mock()
        directory.rglob.return_value = [source]
        with patch.object(reader, 'sha', return_value='synthetic-hash'):
            with self.assertRaisesRegex(ValueError, 'Duplicate task result'):
                reader.unique_results(directory)

    def test_partial_or_changed_runtime_settings_block_readout(self):
        plan = {'tasks': ['task_1'], 'candidate': 'submissions/fixture', 'settings': {'harness': 'fixture'}}
        record = {'tasks': ['task_1'], 'bundle': 'submissions/fixture', 'harness': 'fixture'}
        with self.assertRaisesRegex(AssertionError, 'still-running'):
            reader.validate_run(record, plan)
        record['finished_utc'] = 'synthetic-finished'
        reader.validate_run(record, plan)
        record['harness'] = 'different'
        with self.assertRaisesRegex(AssertionError, 'Settings drift'):
            reader.validate_run(record, plan)

    def test_locate_success_requires_unambiguous_matching_first_call(self):
        call = {'function_name': 'run_skill_script', 'arguments': {'skill_name': 'locate', 'file_path': 'scripts/locate.py'}}
        trace = {'steps': [{'tool_calls': [call], 'observation': {'content': '{"status":"success"}'}}]}
        self.assertEqual(reader.first_locate_call(trace), 'LOCATE_FIRST_SUCCESS')
        multiple = copy.deepcopy(trace)
        multiple['steps'][0]['tool_calls'].append({'function_name': 'read_file', 'arguments': {}})
        self.assertEqual(reader.first_locate_call(multiple), 'LOCATE_FIRST_MULTIPLE_CALLS_OBSERVATION_AMBIGUOUS')
        unknown = copy.deepcopy(trace)
        unknown['steps'][0]['observation']['content'] = 'not structured'
        self.assertEqual(reader.first_locate_call(unknown), 'LOCATE_FIRST_OBSERVATION_UNKNOWN')
        wrong = copy.deepcopy(trace)
        wrong['steps'][0]['tool_calls'][0]['arguments']['skill_name'] = 'lookup'
        self.assertEqual(reader.first_locate_call(wrong), 'FIRST_TOOL_NOT_LOCATE')


if __name__ == '__main__':
    unittest.main()
