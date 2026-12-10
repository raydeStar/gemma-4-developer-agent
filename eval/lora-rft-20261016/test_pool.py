"""Synthetic CPU checks for the pool converter, the per-file assembler and the staged launch dataset."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
import zipfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build_pool_dataset
import pool_fetch


def row(iid, repo, recipe):
    return {'instance_id': iid, 'repo': repo, 'environment_recipe': recipe}


class PlanTests(unittest.TestCase):
    def test_majority_recipe_keeps_prefix_and_minority_is_routed(self):
        env_of, recipe_of, overrides = build_pool_dataset.plan_environments([
            row('mpmath_1', 'mpmath/mpmath', 'r/mpmath-r3'), row('mpmath_2', 'mpmath/mpmath', 'r/mpmath-r3'),
            row('mpmath_3', 'mpmath/mpmath', 'r/mpmath-r2'), row('flask_4', 'pallets/flask', 't/flask')])
        self.assertEqual(env_of, {'mpmath_1': 'mpmath', 'mpmath_2': 'mpmath', 'mpmath_3': 'mpmath-r2', 'flask_4': 'flask'})
        self.assertEqual(recipe_of['mpmath'], 'r/mpmath-r3')
        self.assertEqual(overrides, {'mpmath_3': 'mpmath-r2'})

    def test_prefix_collision_across_repositories_gets_distinct_environments(self):
        env_of, recipe_of, overrides = build_pool_dataset.plan_environments([
            row('core_1', 'a/core', 'r/core'), row('core_2', 'a/core', 'r/core'), row('core_3', 'b/core', 'r/core-b')])
        self.assertEqual(env_of['core_1'], 'core')
        self.assertNotEqual(env_of['core_3'], 'core')
        self.assertEqual(recipe_of[env_of['core_3']], 'r/core-b')
        self.assertEqual(set(overrides), {'core_3'})

    def test_same_recipe_name_from_two_repositories_does_not_collide(self):
        env_of, recipe_of, _ = build_pool_dataset.plan_environments([
            row('x_1', 'a/x', 'r1/x-env'), row('x_2', 'a/x', 'r1/x-env'),
            row('x_3', 'b/x', 'r2/x-env'), row('x_4', 'c/x', 'r3/x-env')])
        self.assertEqual(len({env_of[i] for i in ('x_1', 'x_3', 'x_4')}), 3)
        self.assertEqual(len(recipe_of), 3)


class AssembleTests(unittest.TestCase):
    def fixture(self, root):
        launch, store = root / 'launch', root / 'store'
        launch.mkdir(); store.mkdir()
        small = {'tasks.jsonl': b'{"instance_id": "a_1"}\n', 'env/a/requirements.lock': b'x==1\n',
                 'task-metadata.json': b'{}\n', 'workspace_sitecustomize.py': b'SHIM=1\n'}
        snaps = {'snapshots/a_1.tgz': b'snapshot one', 'snapshots/a_2.tgz': b'snapshot two'}
        files = {k: {'size': len(v), 'sha256': hashlib.sha256(v).hexdigest()} for k, v in {**small, **snaps}.items()}
        for name, data in small.items():
            (launch / pool_fetch.flat_name(name)).write_bytes(data)
        for name, data in snaps.items():
            (store / Path(name).name).write_bytes(data)
        manifest = {'tasks': 2, 'snapshot_bytes': 24, 'files': files,
                    'remote_snapshots': {k: {'dataset': 'o/d', 'path': 'inputs/' + k} for k in snaps}}
        (launch / pool_fetch.flat_name('pool-manifest.json')).write_text(json.dumps(manifest))
        return launch, store, manifest

    def test_assembles_and_verifies_every_byte(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); launch, store, manifest = self.fixture(root)
            calls = []
            def fetch(dataset, remote, destination):
                calls.append((dataset, remote))
                destination.write_bytes((store / Path(remote).name).read_bytes())
            pool_fetch.assemble(launch, root / 'pool', fetch=fetch, log=lambda *_: None)
            self.assertEqual(sorted(calls), [('o/d', 'inputs/snapshots/a_1.tgz'), ('o/d', 'inputs/snapshots/a_2.tgz')])
            self.assertEqual((root / 'pool/env/a/requirements.lock').read_bytes(), b'x==1\n')
            self.assertTrue((root / 'pool/pool-manifest.json').is_file())

    def test_corrupt_transfer_is_retried_then_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); launch, store, _ = self.fixture(root)
            seen = []
            def flaky(dataset, remote, destination):
                seen.append(remote)
                good = (store / Path(remote).name).read_bytes()
                destination.write_bytes(good if seen.count(remote) > 1 else b'truncated')
            pool_fetch.assemble(launch, root / 'pool', fetch=flaky, log=lambda *_: None)
            self.assertEqual(len(seen), 4)
            def broken(dataset, remote, destination):
                destination.write_bytes(b'wrong bytes')
            with self.assertRaisesRegex(RuntimeError, 'Could not fetch'):
                pool_fetch.assemble(launch, root / 'pool2', fetch=broken, attempts=2, log=lambda *_: None)
            self.assertFalse(any((root / 'pool2/snapshots').iterdir()))  # no unverified bytes left behind

    def test_rate_limit_backs_off_then_succeeds(self):
        # 10-16 Colab control: parallel per-file downloads hit 429 on Kaggle's metadata API.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); launch, store, _ = self.fixture(root)
            seen, waits = [], []
            def limited(dataset, remote, destination):
                seen.append(remote)
                if seen.count(remote) == 1:
                    raise RuntimeError('kaggle download failed: 429 Client Error: Too Many Requests')
                destination.write_bytes((store / Path(remote).name).read_bytes())
            pool_fetch.assemble(launch, root / 'pool', fetch=limited, log=lambda *_: None, sleep=waits.append)
            self.assertEqual(len(seen), 4)
            self.assertEqual(sorted(w for w in waits if w >= 30), [30, 30])  # one backoff per snapshot
            self.assertIn(1.5, waits)  # paced after each success

    def test_tampered_small_file_and_unsafe_paths_are_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); launch, store, manifest = self.fixture(root)
            (launch / pool_fetch.flat_name('env/a/requirements.lock')).write_bytes(b'x==2\n')
            with self.assertRaisesRegex(ValueError, 'missing or changed'):
                pool_fetch.assemble(launch, root / 'pool', fetch=lambda *a: None, log=lambda *_: None)
        for bad in ('../x', '/abs', 'a/../b', 'a\\b', ''):
            with self.assertRaises(ValueError):
                pool_fetch.relative_path(bad)

    def test_kaggle_fetch_handles_zip_wrapped_single_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            def fake_run(command, **kwargs):
                directory = Path(command[command.index('-p') + 1])
                with zipfile.ZipFile(directory / 'a_1.tgz.zip', 'w') as archive:
                    archive.writestr('a_1.tgz', b'payload')
                return subprocess.CompletedProcess(command, 0, '', '')
            with mock.patch.object(pool_fetch.subprocess, 'run', fake_run):
                pool_fetch.kaggle_fetch('o/d', 'inputs/snapshots/a_1.tgz', root / 'a_1.tgz')
            self.assertEqual((root / 'a_1.tgz').read_bytes(), b'payload')
            self.assertEqual(sorted(p.name for p in root.iterdir()), ['a_1.tgz'])
            def failing(command, **kwargs):
                return subprocess.CompletedProcess(command, 1, '404 Client Error', '')
            with mock.patch.object(pool_fetch.subprocess, 'run', failing):
                with self.assertRaises(RuntimeError):
                    pool_fetch.kaggle_fetch('o/d', 'inputs/snapshots/a_2.tgz', root / 'a_2.tgz')


class StagedDatasetTests(unittest.TestCase):
    """Checks the real staged dataset when present (built by stage_launch_dataset.py)."""
    def setUp(self):
        self.stage = HERE / 'dataset'
        if not (self.stage / 'members.json').is_file():
            self.skipTest('launch dataset not staged')

    def test_members_configs_and_bundles(self):
        members = json.loads((self.stage / 'members.json').read_text())
        names = {p.name for p in self.stage.iterdir()}
        self.assertEqual(names - set(members), {'members.json', 'dataset-metadata.json'})
        self.assertLess(len(names), 200)
        for name, digest in members.items():
            self.assertEqual(hashlib.sha256((self.stage / name).read_bytes()).hexdigest(), digest, name)
        a = sorted(n for n in members if n.startswith('v5l-a__'))
        self.assertTrue(a)
        self.assertEqual([members[n] for n in a], [members['v5l-b__' + n[len('v5l-a__'):]] for n in a])
        generation = json.loads((self.stage / 'bench_config.json').read_text())
        controls = json.loads((self.stage / 'controls_config.json').read_text())
        self.assertEqual(generation['bundles'], ['v5l-a', 'v5l-b'])
        self.assertEqual((generation['task_parallel'], generation['concurrency'], generation['time_scale']), (3, 2, 1.6))
        self.assertEqual(sorted(generation['tasks']), sorted(controls['tasks']))
        self.assertTrue(controls['patch_validation'])
        self.assertNotIn('patch_validation', generation)
        metadata = json.loads((self.stage / 'dataset-metadata.json').read_text())
        self.assertTrue(metadata['isPrivate'])

    def test_boot_cells_pin_the_staged_launchers(self):
        members = json.loads((self.stage / 'members.json').read_text())
        self.assertIn(members['launch.py'], (HERE / 'boot_generation.py').read_text())
        self.assertIn(members['control_launch.py'], (HERE / 'boot_controls.py').read_text())

    def test_pool_round_trip_from_staged_files(self):
        """Assemble the full pool from the staged flat files plus local snapshot bytes (hard links, no copy)."""
        import os
        manifest = json.loads((self.stage / pool_fetch.flat_name('pool-manifest.json')).read_text())
        def local(dataset, remote, destination):
            self.assertEqual(dataset, 'raydestar/gemma-lora-cpu-20261014')
            source = build_pool_dataset.INPUTS / remote[len('inputs/'):]
            try:
                os.link(source, destination)
            except OSError:
                destination.write_bytes(source.read_bytes())
        with tempfile.TemporaryDirectory(dir=HERE) as tmp:
            pool_fetch.assemble(self.stage, Path(tmp) / 'pool', fetch=local, workers=8, log=lambda *_: None)
            self.assertEqual(len(manifest['remote_snapshots']), manifest['tasks'])


if __name__ == '__main__':
    unittest.main()
