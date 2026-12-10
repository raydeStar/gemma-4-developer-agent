import unittest
import json
from pathlib import Path
import tempfile
from read_results import trace_counts, read_arm


class TraceCounterTests(unittest.TestCase):
    def test_cutoff_parent_recovers_partial_group_results_without_inventing_missing_rows(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); (root / 'groups/toy').mkdir(parents=True)
            (root / 'summary.json').write_text(json.dumps({'runs': []}))
            row = {'bundle': 'toy', 'task': 't1', 'resolved': True}
            (root / 'groups/toy/summary.json').write_text(json.dumps({'runs': [row]}))
            report = read_arm([root], 'toy', ['t1', 't2'], [])
            self.assertEqual(report['returned'], 1)
            self.assertEqual(report['resolved'], 1)
            self.assertEqual(report['missing'], ['t2'])
            self.assertEqual(report['trace_coverage'], 0)

    def test_conflicting_parent_and_group_rows_are_not_silently_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); (root / 'groups/toy').mkdir(parents=True)
            row = {'bundle': 'toy', 'task': 't1', 'resolved': True}
            (root / 'summary.json').write_text(json.dumps({'runs': [row]}))
            row['resolved'] = False
            (root / 'groups/toy/summary.json').write_text(json.dumps({'runs': [row]}))
            with self.assertRaisesRegex(ValueError, 'Conflicting'):
                read_arm([root], 'toy', ['t1'], [])

    def test_repetition_is_order_insensitive_args_after_first(self):
        tools = [{'function': {'name': 'toy', 'parameters': {'type': 'object'}}}]
        trace = {'steps': [{'tool_calls': [
            {'function_name': 'toy', 'arguments': {'a': 1, 'b': 2}},
            {'function_name': 'toy', 'arguments': {'b': 2, 'a': 1}},
            {'function_name': 'toy', 'arguments': {'a': 2}}]}]}
        self.assertEqual(trace_counts(trace, tools)['identical_repeated_calls'], 1)

    def test_unknown_missing_required_and_wrong_type_are_invalid(self):
        tools = [{'function': {'name': 'toy', 'parameters': {'type': 'object', 'required': ['path'],
                  'properties': {'path': {'type': 'string'}}}}}]
        trace = {'steps': [{'tool_calls': [{'function_name': 'toy', 'arguments': {}},
                   {'function_name': 'toy', 'arguments': {'path': []}},
                   {'function_name': 'unknown', 'arguments': {}},
                   {'function_name': 'toy', 'arguments': {'path': 'ok'}}]}]}
        result = trace_counts(trace, tools)
        self.assertEqual(result['schema_invalid_calls'], 3)
        self.assertEqual(result['trace_calls'], 4)

    def test_non_call_steps_do_not_become_retries(self):
        self.assertEqual(trace_counts({'steps': [{'source': 'user'}, {'source': 'agent', 'tool_calls': []}]}, [])['trace_calls'], 0)


if __name__ == '__main__': unittest.main()
