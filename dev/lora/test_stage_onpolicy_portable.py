"""Synthetic staging boundaries; no task contents or model calls."""
import json
from pathlib import Path
import tempfile
import unittest

from stage_onpolicy_portable import frozen_sources, selected_rows, sha


class PortableStagingTests(unittest.TestCase):
    def test_task_source_drift_rejected_against_original_plan(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); (root / 'source').mkdir()
            path = root / 'source/tasks-all.jsonl'; path.write_bytes(b'synthetic source')
            (root / 'plan.json').write_text(json.dumps({'task_file_sha256': sha(path)}))
            self.assertEqual(frozen_sources([path])[str(path)]['sha256'], sha(path))
            path.write_bytes(b'changed source')
            with self.assertRaisesRegex(ValueError, 'qualification plan'):
                frozen_sources([path])

    def test_unadmitted_rows_are_not_decoded_and_selected_bytes_are_exact(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'tasks.jsonl'
            row = {'instance_id': 'toy_1', 'repo': 'test/mock_repo', 'base_commit': 'test', 'problem_statement': 'Synthetic'}
            raw = (json.dumps(row) + '\n').encode()
            # Deliberately invalid remainder proves the non-admitted row is skipped before decoding.
            path.write_bytes(b'{"instance_id": "excluded_0", INVALID REMAINDER\n' + raw)
            result = selected_rows([path], {'toy_1': row})
            self.assertEqual(result, {'toy_1': raw})

    def test_missing_duplicate_or_changed_admitted_metadata_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'tasks.jsonl'
            row = {'instance_id': 'toy_1', 'repo': 'test/mock_repo', 'base_commit': 'test'}
            raw = (json.dumps(row) + '\n').encode()
            for body, admitted in [(b'', row), (raw + raw, row), (raw, {**row, 'base_commit': 'changed'})]:
                path.write_bytes(body)
                with self.subTest(body=body), self.assertRaises(ValueError):
                    selected_rows([path], {'toy_1': admitted})


if __name__ == '__main__':
    unittest.main()
