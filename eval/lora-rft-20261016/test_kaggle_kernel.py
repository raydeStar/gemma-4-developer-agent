"""Synthetic CPU checks for the Kaggle 4xL4 generation kernel and the Colab split option. No Kaggle calls."""
import ast
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
KERNEL_DIR = HERE / 'kaggle-kernel'
STAGE = HERE / 'dataset-v2'  # the published raydestar/gemma-lora-rft-20261016 (sizes matched 2026-10-16)
HELDOUT_KERNEL = HERE.parents[0] / 'kaggle-heldout-bench/kernel/kernel-metadata.json'
sys.path.insert(0, str(HERE))
import pool_fetch
import stage_launch_dataset

spec = importlib.util.spec_from_file_location('rft_kernel', KERNEL_DIR / 'gemma_lora_rft_gen_l4.py')
kernel = importlib.util.module_from_spec(spec)
spec.loader.exec_module(kernel)  # module name is not __main__, so nothing runs


def can_symlink():
    with tempfile.TemporaryDirectory() as tmp:
        try:
            (Path(tmp) / 'b').symlink_to(Path(tmp) / 'a')
            return True
        except OSError:
            return False


class MetadataTests(unittest.TestCase):
    def test_kernel_metadata(self):
        meta = json.loads((KERNEL_DIR / 'kernel-metadata.json').read_text())
        heldout = json.loads(HELDOUT_KERNEL.read_text())
        self.assertEqual(meta['id'], 'raydestar/' + meta['title'])
        self.assertTrue((KERNEL_DIR / meta['code_file']).is_file())
        self.assertEqual((meta['language'], meta['kernel_type']), ('python', 'script'))
        self.assertIs(meta['is_private'], True)
        self.assertIs(meta['enable_gpu'], True)
        self.assertIs(meta['enable_internet'], False)  # 4xL4 requires the competition, which forbids internet
        self.assertIs(meta['enable_tpu'], False)
        # Same GPU request, image pin, model, competition and internet setting as the held-out 4xL4 runner.
        for key in ('machine_shape', 'docker_image', 'model_sources', 'competition_sources', 'enable_internet'):
            self.assertEqual(meta[key], heldout[key], key)
        self.assertEqual(meta['machine_shape'], 'NvidiaL4')
        self.assertEqual(meta['competition_sources'], ['gemma-4-developer-agent'])
        self.assertEqual(set(meta['dataset_sources']), {kernel.LAUNCH_DATASET, kernel.SNAPSHOT_DATASET,
                                                        kernel.WHEELHOUSE_DATASET, kernel.OFFLINE_DATASET})
        self.assertEqual(meta['model_sources'][0].replace('/Other/', '/other/'), kernel.MODEL_HANDLE)

    def test_script_compiles_and_defaults(self):
        compile((KERNEL_DIR / 'gemma_lora_rft_gen_l4.py').read_text(), 'kernel', 'exec')
        self.assertEqual(kernel.BUNDLES, ['v5l-a'])
        self.assertIsNone(kernel.GROUP_PARALLEL)
        self.assertLessEqual(kernel.KILL_AT_MIN + kernel.FINALIZE_MIN + 60, kernel.SESSION_LIMIT_MIN)
        self.assertEqual(kernel.label_for(['v5l-a']), 'lora-rft-generation-v5l-a-kaggle-l4-20261016')


class MountFetchTests(unittest.TestCase):
    def fixture(self, root, nested):
        """A launch dir like the staged dataset plus a snapshot dataset mounted as Kaggle would."""
        ki = root / 'kaggle-input'
        launch = ki / 'launch'
        launch.mkdir(parents=True)
        mount = ki / ('datasets/o/snaps' if nested else 'snaps')
        small = {'tasks.jsonl': b'{"instance_id": "a_1"}\n', 'env/a/requirements.lock': b'x==1\n',
                 'task-metadata.json': b'{}\n', 'workspace_sitecustomize.py': b'SHIM=1\n'}
        snaps = {'snapshots/a_1.tgz': b'snapshot one', 'snapshots/a_2.tgz': b'snapshot two'}
        files = {k: {'size': len(v), 'sha256': hashlib.sha256(v).hexdigest()} for k, v in {**small, **snaps}.items()}
        for name, data in small.items():
            (launch / pool_fetch.flat_name(name)).write_bytes(data)
        for name, data in snaps.items():
            target = mount / 'inputs' / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        manifest = {'tasks': 2, 'snapshot_bytes': 24, 'files': files,
                    'remote_snapshots': {k: {'dataset': 'o/snaps', 'path': 'inputs/' + k} for k in snaps}}
        (launch / pool_fetch.flat_name('pool-manifest.json')).write_text(json.dumps(manifest))
        return ki, launch, mount

    def test_locate_both_mount_layouts(self):
        for nested in (True, False):
            with tempfile.TemporaryDirectory() as tmp:
                ki, _, mount = self.fixture(Path(tmp), nested)
                found = kernel.locate(kernel.mount_candidates(ki, 'o/snaps'), 'inputs/snapshots')
                self.assertEqual(found, mount)
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(FileNotFoundError):
                kernel.locate(kernel.mount_candidates(Path(tmp), 'o/snaps'), 'inputs/snapshots')

    def assemble(self, mode, nested=True):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ki, launch, mount = self.fixture(root, nested)
            src = kernel.locate(kernel.mount_candidates(ki, 'o/snaps'), 'inputs/snapshots')
            pool_fetch.assemble(launch, root / 'pool', fetch=kernel.mounted_fetch({'o/snaps': src}, mode),
                                workers=4, attempts=2, pause=0, log=lambda *_: None)
            out = root / 'pool/snapshots/a_2.tgz'
            self.assertEqual(out.read_bytes(), b'snapshot two')
            self.assertEqual(out.is_symlink(), mode == 'symlink')
            self.assertEqual((root / 'pool/env/a/requirements.lock').read_bytes(), b'x==1\n')
            self.assertEqual((mount / 'inputs/snapshots/a_1.tgz').read_bytes(), b'snapshot one')  # source untouched

    def test_copy_mode_assembles_and_verifies(self):
        self.assemble('copy', nested=True)
        self.assemble('copy', nested=False)

    @unittest.skipUnless(can_symlink(), 'symlinks need privileges on this host')
    def test_symlink_mode_assembles_and_verifies(self):
        self.assemble('symlink')

    def test_corrupt_missing_or_unattached_sources_are_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ki, launch, mount = self.fixture(root, True)
            (mount / 'inputs/snapshots/a_1.tgz').write_bytes(b'snapshot 0ne')  # same size, wrong bytes
            with self.assertRaisesRegex(RuntimeError, 'Could not fetch'):
                pool_fetch.assemble(launch, root / 'p1', fetch=kernel.mounted_fetch({'o/snaps': mount}, 'copy'),
                                    attempts=2, pause=0, log=lambda *_: None, sleep=lambda *_: None)
            self.assertFalse((root / 'p1/snapshots/a_1.tgz').exists())  # no unverified bytes left behind
            (mount / 'inputs/snapshots/a_1.tgz').unlink()
            fetch = kernel.mounted_fetch({'o/snaps': mount}, 'copy')
            with self.assertRaises(FileNotFoundError):
                fetch('o/snaps', 'inputs/snapshots/a_1.tgz', root / 'x.tgz')
            with self.assertRaises(KeyError):
                fetch('o/other', 'inputs/snapshots/a_2.tgz', root / 'x.tgz')
            for bad in ('../x', '/abs', 'a/../b', 'a\\b', ''):
                with self.assertRaises(ValueError):
                    fetch('o/snaps', bad, root / 'x.tgz')
        with self.assertRaises(ValueError):
            kernel.mounted_fetch({}, 'hardlink')

    def test_snapshot_mode_choice(self):
        gib = 2 ** 30
        self.assertEqual(kernel.snapshot_mode('auto', 100 * gib, 7 * gib), 'copy')
        self.assertEqual(kernel.snapshot_mode('auto', 30 * gib, 7 * gib), 'symlink')
        self.assertEqual(kernel.snapshot_mode('copy', 1, 7 * gib), 'copy')


class ConfigTests(unittest.TestCase):
    queue = json.loads((STAGE / 'queue.json').read_text())

    def test_bundle_subset_keeps_staged_settings(self):
        base = self.queue['configs']['generation']
        config = kernel.select_config(self.queue, ['v5l-a'], 540)
        self.assertEqual(config['bundles'], ['v5l-a'])
        self.assertEqual(config['max_bench_minutes'], 540)
        for key in ('tasks', 'task_parallel', 'concurrency', 'group_parallel', 'time_scale', 'model_handle',
                    'task_source', 'heldout_dir', 'heldout_work', 'bench_dataset', 'mode'):
            self.assertEqual(config[key], base[key], key)
        self.assertEqual((config['task_parallel'], config['concurrency'], config['group_parallel'],
                          config['time_scale']), (3, 2, 3, 1.6))
        self.assertEqual(len(config['tasks']), 202)
        self.assertEqual(self.queue['configs']['generation']['bundles'], ['v5l-a', 'v5l-b'])  # input not mutated
        self.assertEqual(kernel.select_config(self.queue, ['v5l-b', 'v5l-a'], 100)['bundles'], ['v5l-a', 'v5l-b'])
        self.assertEqual(kernel.select_config(self.queue, ['v5l-a'], 100, group_parallel=4)['group_parallel'], 4)

    def test_bad_bundle_selections_are_refused(self):
        for bad in ([], ['v5l-c'], ['v5l-a', 'v5l-a'], ['B00']):
            with self.assertRaises(ValueError):
                kernel.select_config(self.queue, bad, 100)
        with self.assertRaises(ValueError):
            kernel.select_config(self.queue, ['v5l-a'], 100, group_parallel=0)

    def test_time_budget(self):
        self.assertEqual(kernel.bench_minutes(25), 540)
        # Latest new-attempt start = launch + setup allowance + bench minutes; tail and finalize still fit 12 h.
        for elapsed in (10, 25, 60, 120):
            last_start = elapsed + kernel.SERVER_SETUP_MIN + kernel.bench_minutes(elapsed)
            self.assertEqual(last_start + kernel.TAIL_MIN, kernel.KILL_AT_MIN)
        self.assertLessEqual(kernel.KILL_AT_MIN + kernel.FINALIZE_MIN, 10.5 * 60)
        with self.assertRaises(RuntimeError):
            kernel.bench_minutes(520)

    def test_tally_counts_partial_runs(self):
        config = {'tasks': ['a_1', 'a_2', 'a_3'], 'bundles': ['v5l-a']}
        rows = {('a_1', 'v5l-a'): {'resolved': True}, ('a_2', 'v5l-a'): {'resolved': False, 'test_exit_code': 2},
                ('a_3', 'v5l-a'): {'skipped': 'bench time cap'}}
        t = kernel.tally(rows, config)
        self.assertEqual((t['expected'], t['attempted'], t['skipped_time_cap'], t['missing']), (3, 2, 1, 0))
        self.assertEqual((t['resolved'], t['infrastructure_rows']), ({'v5l-a': 1}, 1))
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            (out / 'groups/a_1').mkdir(parents=True)
            (out / 'groups/a_1/summary.json').write_text(json.dumps({'runs': [
                {'task': 'a_1', 'bundle': 'v5l-a', 'resolved': True}]}))
            (out / 'groups/a_2').mkdir()
            (out / 'groups/a_2/summary.json').write_text('{"runs": [')  # being written
            self.assertEqual(list(kernel.read_rows(out)), [('a_1', 'v5l-a')])


class StagedInputTests(unittest.TestCase):
    def test_staged_members_and_offline_runtime_pin(self):
        members = kernel.verify_members(STAGE)
        self.assertIn('pool_fetch.py', members)
        self.assertEqual(json.loads((STAGE / 'bench_config.json').read_text()),
                         json.loads((STAGE / 'queue.json').read_text())['configs']['generation'])
        staged = HERE.parent / 'offline-wheels-20261016/dataset/offline_runtime.py'
        self.assertEqual(hashlib.sha256(staged.read_bytes()).hexdigest(), kernel.OFFLINE_RUNTIME_SHA256)

    def test_snapshot_manifest_points_at_the_attached_dataset(self):
        manifest = json.loads((STAGE / pool_fetch.flat_name('pool-manifest.json')).read_text())
        self.assertEqual({s['dataset'] for s in manifest['remote_snapshots'].values()}, {kernel.SNAPSHOT_DATASET})
        self.assertTrue(all(s['path'].startswith('inputs/snapshots/') for s in manifest['remote_snapshots'].values()))
        self.assertEqual(manifest['tasks'], 202)


class ColabSplitTests(unittest.TestCase):
    """boot_generation.py's split block, run against the real staged launch.py bytes."""
    boot = (HERE / 'boot_generation.py').read_text()
    launch = (STAGE / 'launch.py').read_bytes()

    def split(self, bundles, group_parallel=None):
        tree = ast.parse(self.boot)
        block = [n for n in tree.body if isinstance(n, ast.If) and 'BUNDLES' in ast.unparse(n.test)]
        self.assertEqual(len(block), 1)
        ns = {'source': self.launch, 'BUNDLES': bundles, 'GROUP_PARALLEL': group_parallel}
        exec(compile(ast.Module(body=block, type_ignores=[]), 'boot', 'exec'), ns)
        return ns['source']

    def test_defaults_leave_launch_bytes_unchanged(self):
        self.assertIn('BUNDLES=None', self.boot)
        self.assertIn('GROUP_PARALLEL=None', self.boot)
        self.assertEqual(self.split(None), self.launch)
        members = json.loads((STAGE / 'members.json').read_text())
        self.assertIn(members['launch.py'], self.boot)
        self.assertEqual(hashlib.sha256(self.launch).hexdigest(), members['launch.py'])

    def test_v5l_b_only(self):
        text = self.split(['v5l-b'], 6).decode()
        compile(text, 'launch.py', 'exec')
        self.assertIn("LABEL='lora-rft-generation-v5l-b-colab-20261016'", text)
        line = next(l for l in text.splitlines() if 'config={**queue' in l).strip()
        queue = json.loads((STAGE / 'queue.json').read_text())
        phase = 'generation'
        config = eval(line.split('=', 1)[1], {'queue': queue, 'phase': phase})
        self.assertEqual(config['bundles'], ['v5l-b'])
        self.assertEqual(config['group_parallel'], 6)
        self.assertEqual((config['task_parallel'], config['concurrency'], config['time_scale']), (3, 2, 1.6))
        self.assertEqual(config['tasks'], queue['configs'][phase]['tasks'])
        self.assertEqual(self.split(['v5l-b']).decode().count("'group_parallel'"), 0)

    def test_bad_selection_refused(self):
        for bad in (['v5l-c'], ['v5l-b', 'v5l-b']):
            with self.assertRaises(AssertionError):
                self.split(bad)

    def test_stager_template_matches_boot_cell(self):
        for part in (stage_launch_dataset.BOOT_SETTINGS.strip(), stage_launch_dataset.BOOT_SPLIT.strip()):
            self.assertIn(part, self.boot)


if __name__ == '__main__':
    unittest.main()
