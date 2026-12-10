"""Synthetic CPU checks for the complete-arm 250-minute runtime gate."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from dev.loop.project_hosted_time import load_rows, main, project


class RuntimeProjectionTests(unittest.TestCase):
    def test_250_minute_boundary(self):
        for seconds, expected in [(290.4, True), (290.41, False)]:
            result = project([{'wall_seconds': seconds}], 'wall_seconds', scale=1,
                             task_counts=(50,), overheads=(0,), limit=250, expected_tasks=1)
            self.assertEqual(result['passes'], expected)

    def test_missing_and_invalid_time_fail_closed(self):
        for value in [None, 0, -1, float('nan'), float('inf'), True, '300']:
            with self.subTest(value=value), self.assertRaises(ValueError):
                project([{'wall_seconds': value}], 'wall_seconds')
        with self.assertRaises(ValueError):
            project([{'wall_seconds': 300}], 'wall_seconds', expected_tasks=54)

    def test_one_complete_arm_ignores_nested_copies(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            rows = [{'task': f'r_{i}', 'bundle': arm, 'wall_seconds': 300}
                    for arm in ('baseline', 'candidate') for i in range(2)]
            data = {'config': {'tasks': ['r_0', 'r_1']}, 'runs': rows}
            (root / 'summary.json').write_text(json.dumps(data))
            (root / 'task_results.jsonl').write_text('{"duration_seconds":1}\n')
            with self.assertRaises(ValueError):
                load_rows(root)
            chosen, field = load_rows(root, 'candidate')
            self.assertEqual((len(chosen), field), (2, 'wall_seconds'))
            data['runs'] = rows + [rows[-1]]
            (root / 'summary.json').write_text(json.dumps(data))
            with self.assertRaises(ValueError):
                load_rows(root, 'candidate')
            data['runs'] = rows[:-1]
            (root / 'summary.json').write_text(json.dumps(data))
            with self.assertRaises(ValueError):
                load_rows(root, 'candidate')

    def test_gate_exit_and_no_recap_escape(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'summary.json'
            path.write_text(json.dumps({'runs': [{'task': 'r_1', 'wall_seconds': 300}]}))
            args = [str(path), '--expected-tasks', '1', '--tasks', '50', '--scale', '1',
                    '--overhead', '0', '--limit-minutes', '250', '--enforce', '--json']
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(main(args), 1)
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as error:
                main(args + ['--cap', '1'])
            self.assertEqual(error.exception.code, 2)


if __name__ == '__main__':
    unittest.main()
