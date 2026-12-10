"""Exercise portable environment construction using synthetic package metadata."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import onpolicy_environments as envs


class PortableEnvironmentTests(unittest.TestCase):
    def fixture(self, root):
        data = root / 'data'; data.mkdir()
        for name, body in {'task.jsonl': b'synthetic task bytes', 'snapshots/toy_1.tgz': b'snapshot',
                           'environments/toy/requirements.lock': b'',
                           'base-metadata/toy_1/toy-1.dist-info/METADATA': b'Name: toy\nVersion: 1\n',
                           'workspace-metadata/reservation.json': b'{}'}.items():
            path = data / name; path.parent.mkdir(parents=True, exist_ok=True); path.write_bytes(body)
        (root / 'reservation.json').write_text('{}')
        receipt = data / 'base-metadata/toy_1/metadata-ready.json'
        receipt.write_text(json.dumps({'instance_id': 'toy_1', 'snapshot_sha256': envs.sha(data / 'snapshots/toy_1.tgz'),
                                      'copied_metadata_files': ['toy-1.dist-info/METADATA']}))
        row = {'instance_id': 'toy_1', 'status': 'kept', 'repo': 'synthetic/toy', 'environment_recipe': 'toy',
               'tasks_path': 'task.jsonl', 'tasks_sha256': envs.sha(data / 'task.jsonl'),
               'snapshot_path': 'snapshots/toy_1.tgz', 'snapshot_sha256': envs.sha(data / 'snapshots/toy_1.tgz'),
               'metadata_receipt_sha256': envs.sha(receipt)}
        manifest = {'source_manifest_sha256': 'synthetic', 'roster': [row], 'qualified_tasks': 1,
                    'environments': {'toy': {'requirements_lock': 'environments/toy/requirements.lock',
                                            'sha256': envs.sha(data / 'environments/toy/requirements.lock')}},
                    'exclusion_inputs': {'reservation.json': envs.sha(root / 'reservation.json')}}
        metadata = {'source_manifest_sha256': 'synthetic', 'tasks': 1, 'bindings': {'toy_1': {
            'receipt_sha256': envs.sha(receipt), 'files': {'toy-1.dist-info/METADATA': envs.sha(receipt.parent / 'toy-1.dist-info/METADATA')}}}}
        (data / 'manifest.json').write_text(json.dumps(manifest))
        (data / 'base-metadata/manifest.json').write_text(json.dumps(metadata))
        return data, manifest, metadata

    def test_input_drift_and_reserved_tasks_rejected_before_build(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); data, _, _ = self.fixture(root)
            with patch.object(envs, 'ROOT', root), patch('heldout_exclusions.is_heldout', return_value=False):
                self.assertEqual(envs.inspect_pool(data)[0]['qualified_tasks'], 1)
                (data / 'task.jsonl').write_text('changed bytes')
                with self.assertRaisesRegex(ValueError, 'task or snapshot changed'):
                    envs.inspect_pool(data)
            with patch.object(envs, 'ROOT', root), patch('heldout_exclusions.is_heldout', return_value=True):
                with self.assertRaisesRegex(ValueError, 'reserved task'):
                    envs.inspect_pool(data)

    def test_path_boundary(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for relative in ('../escape', '/absolute', 'foo\\escape'):
                with self.subTest(relative=relative), self.assertRaises(ValueError):
                    envs.inside(root, relative)

    @unittest.skipUnless(os.name == 'posix' and sys.version_info[:2] == (3, 12), 'Linux Python 3.12 integration')
    def test_real_venvs_preserve_distribution_metadata_and_child_shim(self):
        uv = shutil.which('uv') or str(Path.home() / '.local/bin/uv')
        if not Path(uv).exists():
            self.skipTest('uv unavailable')
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); data, _, _ = self.fixture(root)
            work = root / 'built'
            with patch.object(envs, 'ROOT', root), patch('heldout_exclusions.is_heldout', return_value=False):
                result = envs.prepare(data, work, sys.executable, uv,
                                      Path(__file__).resolve().parents[2] / 'eval/heldout',
                                      Path(__file__).resolve().parents[2] / 'dev/kaggle-bench/dataset/bench_heldout.py')
            self.assertEqual(result['state'], 'ENVIRONMENTS_BUILT_CONTROLS_REQUIRED')
            self.assertFalse(result['remote_controls_passed'])
            python = result['routes']['toy_1']['python']
            code = ('import importlib.metadata as m, pathlib, venv;'
                    'assert m.version("toy")=="1";'
                    'assert getattr(venv.EnvBuilder.post_setup,"_heldout_shim_wrapped",False);'
                    'venv.EnvBuilder().create("child");'
                    'assert list(pathlib.Path("child").glob("**/_zzz_heldout_src_shim.pth"));'
                    'print("metadata and nested shim verified")')
            output = subprocess.check_output([python, '-c', code], cwd=root, text=True)
            self.assertIn('nested shim verified', output)
            with patch.object(envs, 'ROOT', root), patch('heldout_exclusions.is_heldout', return_value=False):
                with self.assertRaises(FileExistsError):
                    envs.prepare(data, work, sys.executable, uv,
                                 Path(__file__).resolve().parents[2] / 'eval/heldout',
                                 Path(__file__).resolve().parents[2] / 'dev/kaggle-bench/dataset/bench_heldout.py')


if __name__ == '__main__':
    unittest.main()
