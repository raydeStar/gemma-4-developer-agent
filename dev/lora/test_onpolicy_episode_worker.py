"""Metadata preflight only; invalid inputs never reach an engine or task parser."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from onpolicy_episode_worker import file_sha, validate_inputs


class WorkerInputTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        for name in ('task.jsonl', 'synthetic_0.tgz', 'archive.zip', 'tools.json', 'runtime.json', 'agent.yaml'):
            (self.root / name).write_text('synthetic bytes; not task content')
        identity = {'model': 'toy', 'bundle_sha256': file_sha(self.root / 'archive.zip'),
                    'tools_sha256': file_sha(self.root / 'tools.json'),
                    'runtime_sha256': file_sha(self.root / 'runtime.json')}
        binding = {'bundle_archive_sha256': identity['bundle_sha256'], 'served_model_id': 'toy',
                   'members': {'agent.yaml': file_sha(self.root / 'agent.yaml')}}
        (self.root / 'binding.json').write_text(json.dumps(binding))
        self.request = {'identity': identity, 'attempt': 1, 'evidence_root': str(self.root),
            'destination': str(self.root / 'attempt'), 'task': {'instance_id': 'synthetic_0',
                'repo': 'test/mock_repo', 'status': 'kept', 'snapshot_sha256': file_sha(self.root / 'synthetic_0.tgz')},
            'route': {'environment_root': sys.prefix, 'tasks_path': str(self.root / 'task.jsonl'),
                'tasks_sha256': file_sha(self.root / 'task.jsonl'), 'snapshot_path': str(self.root / 'synthetic_0.tgz'),
                'snapshots_dir': str(self.root)},
            'context': {'endpoint': 'http://127.0.0.1:8000/v1/chat/completions',
                'bundle_archive': str(self.root / 'archive.zip'), 'tools_file': str(self.root / 'tools.json'),
                'runtime_identity_file': str(self.root / 'runtime.json'), 'binding_file': str(self.root / 'binding.json'),
                'bundle_directory': str(self.root)}}

    def test_metadata_preflight_does_not_decode_task_file(self):
        root, destination, binding = validate_inputs(self.request)
        self.assertEqual(root, self.root.resolve())
        self.assertEqual(binding['served_model_id'], 'toy')
        self.assertFalse(destination.exists())
        (self.root / 'synthetic_0.tgz').write_text('changed')
        with self.assertRaisesRegex(ValueError, 'input changed'):
            validate_inputs(self.request)

    def test_remote_endpoint_and_wrong_environment_rejected(self):
        for endpoint in ('https://example.com/v1/chat/completions',
                         'http://key:secret@127.0.0.1:8000/v1/chat/completions',
                         'http://127.0.0.1:8000/v1/chat/completions?key=secret'):
            self.request['context']['endpoint'] = endpoint
            with self.subTest(endpoint=endpoint), patch('onpolicy_episode_worker.file_sha') as read, self.assertRaises(ValueError):
                validate_inputs(self.request)
            read.assert_not_called()
        self.request['context']['endpoint'] = 'http://127.0.0.1:8000/v1/chat/completions'
        self.request['route']['environment_root'] = str(self.root / 'wrong')
        with self.assertRaisesRegex(ValueError, 'interpreter'):
            validate_inputs(self.request)

    def test_changed_bundle_member_and_escaping_destination_rejected(self):
        (self.root / 'agent.yaml').write_text('changed')
        with self.assertRaisesRegex(ValueError, 'bundle changed'):
            validate_inputs(self.request)
        self.request['destination'] = str(self.root.parent / 'outside')
        with self.assertRaisesRegex(ValueError, 'escapes'):
            validate_inputs(self.request)


if __name__ == '__main__':
    unittest.main()
