"""CPU checks: both 4xL4 kernels and everything they execute stay offline; the staged wheels cover every env pin."""
import ast
import hashlib
import json
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest import mock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DATASET = HERE / 'dataset'
sys.path.insert(0, str(HERE))
import offline_runtime
import stage_offline_wheels

KERNELS = {
    'heldout': ROOT / 'eval/kaggle-heldout-bench/kernel',
    'rft': ROOT / 'eval/lora-rft-20261016/kaggle-kernel',
}
# What each kernel executes at runtime from its attached bench dataset (local copies of the published versions).
EXECUTED = {
    'heldout': ROOT / 'eval/dev-loop/full54-v5l-vs-budgetfit-20261016/dataset',
    'rft': ROOT / 'eval/lora-rft-20261016/dataset-v2',
}
EXECUTED_FILES = ('run_bench.py', 'bench_main_gemma.py', 'bench_heldout.py')
NOT_EXECUTED = ('setup_install.py', 'setup_download.py', 'launch.py', 'control_launch.py')
URL = re.compile(r'https?://(?!127\.0\.0\.1[:/])', re.I)


def code_strings(path):
    """String constants that are code, not the module docstring."""
    tree = ast.parse(Path(path).read_text(encoding='utf-8'))
    doc = tree.body[0].value if tree.body and isinstance(tree.body[0], ast.Expr) else None
    return [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str) and n is not doc]


def command_lists(path):
    """Every list/tuple literal of strings (subprocess argv), joined."""
    tree = ast.parse(Path(path).read_text(encoding='utf-8'))
    out = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.List, ast.Tuple)):
            parts = [e.value for e in node.elts if isinstance(e, ast.Constant) and isinstance(e.value, str)]
            if parts:
                out.append(parts)
    return out


def runtime_sources(name):
    meta = json.loads((KERNELS[name] / 'kernel-metadata.json').read_text())
    return [KERNELS[name] / meta['code_file'], DATASET / 'offline_runtime.py'] + \
        [EXECUTED[name] / f for f in EXECUTED_FILES]


class NetworkAuditTests(unittest.TestCase):
    def test_kernels_are_offline_competition_l4(self):
        for name, directory in KERNELS.items():
            meta = json.loads((directory / 'kernel-metadata.json').read_text())
            self.assertIs(meta['enable_internet'], False, name)
            self.assertEqual(meta['competition_sources'], ['gemma-4-developer-agent'], name)
            self.assertEqual(meta['machine_shape'], 'NvidiaL4', name)
            self.assertIn(stage_offline_wheels.SLUG, meta['dataset_sources'], name)
            self.assertIn('metric/gemma-4-developer-agent-wheelhouse', meta['dataset_sources'], name)
            source = (directory / meta['code_file']).read_text()
            self.assertIn("'Expected 4x NVIDIA L4'", source, name)  # GPU assert kept
            pinned = re.search(r"OFFLINE_RUNTIME_SHA256 = '([0-9a-f]{64})'", source).group(1)
            self.assertEqual(pinned, hashlib.sha256((DATASET / 'offline_runtime.py').read_bytes()).hexdigest())

    def test_no_urls_indexes_or_downloads_at_runtime(self):
        for name in KERNELS:
            for path in runtime_sources(name):
                for text in code_strings(path):
                    self.assertIsNone(URL.search(text), f'{path.name}: URL {text[:80]!r}')
                    for banned in ('index-url', 'extra-index', 'apt-get', 'datasets download', 'kernels output',
                                   'competitions download', 'download.pytorch.org', 'huggingface.co'):
                        self.assertNotIn(banned, text, f'{path.name}: {banned}')
                for argv in command_lists(path):
                    if 'kaggle' in argv:
                        self.fail(f'{path.name}: Kaggle API call {argv}')
                    if 'pip' in argv and 'install' in argv:
                        self.assertIn('--no-index', argv, f'{path.name}: pip install without --no-index: {argv}')
                    if 'uv' in argv and 'pip' in argv:
                        self.assertFalse({'--index-url', '--extra-index-url', '--default-index'} & set(argv), argv)

    def test_kernels_do_not_run_the_online_setup_files(self):
        for name, directory in KERNELS.items():
            meta = json.loads((directory / 'kernel-metadata.json').read_text())
            strings = code_strings(directory / meta['code_file'])
            for banned in NOT_EXECUTED:
                self.assertFalse([s for s in strings if banned in s], f'{name} references {banned}')

    def test_bench_uv_calls_take_their_index_from_the_environment(self):
        """bench_heldout runs `uv venv` / `uv pip sync` with no index flags, so UV_OFFLINE/UV_FIND_LINKS govern them."""
        for name in KERNELS:
            text = (EXECUTED[name] / 'bench_heldout.py').read_text()
            self.assertIn("run([uv,'pip','sync','--python',python,portable],log)", text)
            self.assertNotIn('index', text.lower().replace('task_index', ''))
        env = offline_runtime.offline_environment('/w')
        for key, value in {'UV_OFFLINE': '1', 'UV_NO_INDEX': '1', 'UV_FIND_LINKS': '/w',
                           'UV_PYTHON_DOWNLOADS': 'never', 'HF_HUB_OFFLINE': '1', 'VLLM_NO_USAGE_STATS': '1',
                           'LITELLM_LOCAL_MODEL_COST_MAP': 'True'}.items():
            self.assertEqual(env[key], value, key)

    def test_identity_pins_match_setup_install(self):
        text = (EXECUTED['rft'] / 'setup_install.py').read_text()
        self.assertIn(repr(offline_runtime.EXPECTED_PACKAGES), text)
        self.assertIn(repr(offline_runtime.EXPECTED_SOURCES), text)
        self.assertEqual((EXECUTED['heldout'] / 'setup_install.py').read_bytes(),
                         (EXECUTED['rft'] / 'setup_install.py').read_bytes())


class WheelCoverageTests(unittest.TestCase):
    manifest = json.loads((DATASET / 'wheels-manifest.json').read_text())

    @staticmethod
    def key(name, version):
        return re.sub(r'[-_.]+', '-', name).lower(), version

    def test_every_lock_pin_has_a_wheel(self):
        wheels = {self.key(*w.split('-')[:2]) for w in self.manifest['files']}
        sources = stage_offline_wheels.lock_sources()
        self.assertEqual(set(sources), set(self.manifest['lock_sources']))
        self.assertEqual(len(sources), 25)
        for name, path in sources.items():
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(),
                             self.manifest['lock_sources'][name]['sha256'], f'{name} lock changed since staging')
            for req in stage_offline_wheels.requirements(path):
                self.assertIn(self.key(*req.split('==')), wheels, f'{name}: {req}')
        for req in [*stage_offline_wheels.TOOLS, *offline_runtime.TOOLS]:
            self.assertIn(self.key(*req.split('==')), wheels, req)

    def test_rft_routes_only_to_staged_locks(self):
        routes = json.loads((EXECUTED['rft'] / 'pool__env-SLASH-task-environments.json').read_text())
        config = json.loads((EXECUTED['rft'] / 'bench_config.json').read_text())
        envs = {routes.get(t, t.split('_')[0]) for t in config['tasks']}
        self.assertEqual({'pool/' + e for e in envs}, {n for n in self.manifest['lock_sources'] if n.startswith('pool/')})
        queue = json.loads((EXECUTED['heldout'] / 'queue.json').read_text())
        prefixes = {t.split('_')[0] for p in queue['phases'] for t in queue['configs'][p]['tasks']}
        self.assertEqual({'heldout/' + p for p in prefixes},
                         {n for n in self.manifest['lock_sources'] if n.startswith('heldout/')})

    def test_dataset_is_flat_private_and_intact(self):
        names = {p.name for p in DATASET.iterdir()}
        self.assertEqual(names, set(self.manifest['files']) | {'offline_runtime.py', 'wheels-manifest.json',
                                                               'dataset-metadata.json', 'harness-closure.json',
                                                               offline_runtime.STANDALONE})
        self.assertFalse([n for n in names if '+' in n])
        for name, meta in self.manifest['files'].items():
            self.assertEqual((DATASET / name).stat().st_size, meta['size'], name)
        self.assertEqual(self.manifest['offline_runtime_sha256'],
                         hashlib.sha256((DATASET / 'offline_runtime.py').read_bytes()).hexdigest())
        self.assertEqual((DATASET / 'offline_runtime.py').read_bytes(), (HERE / 'offline_runtime.py').read_bytes())
        meta = json.loads((DATASET / 'dataset-metadata.json').read_text())
        self.assertEqual((meta['id'], meta['isPrivate']), (stage_offline_wheels.SLUG, True))
        for wheel in self.manifest['files']:
            tags = wheel[:-4].split('-')[-3:]
            self.assertTrue(re.fullmatch(r'(py2\.)?py3\d*|cp3\d+', tags[0]), wheel)
            self.assertTrue(tags[1] in ('none', 'abi3', 'cp312'), wheel)  # CPython 3.12 ABI or ABI-free
            self.assertTrue(tags[2] == 'any' or 'x86_64' in tags[2], wheel)

    def test_network_free_verification_passed(self):
        report = json.loads((HERE / 'offline-verify-20261016.json').read_text())
        self.assertTrue(report['ok'])
        self.assertEqual(len(report['locks']), 25)
        self.assertEqual(report['rft_prepare_environments']['routes'], 202)


class StarterInstallTests(unittest.TestCase):
    def test_cu128_names_restored_and_cutlass_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name in ('torch_x-2.10.0cu128-cp312-cp312-linux_x86_64.whl', 'vllm-0.19.1-cp38-abi3-x.whl',
                         'nvidia_cutlass-1-py3-none-any.whl'):
                (Path(tmp) / name).write_bytes(b'')
            names = sorted(offline_runtime.starter_wheel_names(tmp).values())
        self.assertEqual(names, ['torch_x-2.10.0+cu128-cp312-cp312-linux_x86_64.whl', 'vllm-0.19.1-cp38-abi3-x.whl'])

    def test_setup_commands_are_local_only(self):
        """Run setup() with subprocess mocked: every pip call is --no-index, uv runs offline, the farm is the base."""
        try:
            with tempfile.TemporaryDirectory() as t:
                (Path(t) / 'b').symlink_to(Path(t) / 'a')
        except OSError:
            self.skipTest('symlinks need privileges on this host')
        calls = []
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            wheelhouse, content = tmp / 'wheelhouse', tmp / 'content'
            wheelhouse.mkdir()
            (wheelhouse / 'vllm-0.19.1-cp38-abi3-x.whl').write_bytes(b'')
            (tmp / 'bin').mkdir()
            for tool in ('uv', 'py-spy'):
                (tmp / 'bin' / tool).write_text('')
            fake_python = tmp / 'bin/python'
            fake_python.write_text('')
            site = content / 'py312/lib/python3.12/site-packages'

            def fake_run(command, **kwargs):
                command = list(map(str, command))
                calls.append(command)
                if command[1:2] == ['venv']:
                    (Path(command[-1]) / 'lib/python3.12/site-packages').mkdir(parents=True)
                    (Path(command[-1]) / 'bin').mkdir()
                return mock.Mock(returncode=0, stdout='uv 0.12.7', stderr='')
            good = json.dumps({'packages': offline_runtime.EXPECTED_PACKAGES, 'sources': offline_runtime.EXPECTED_SOURCES,
                               'vllm_site': str(site)})
            farm = mock.Mock(return_value={'linked': {'vllm': '0.19.1'}, 'missing': []})
            env_before = dict(offline_runtime.os.environ)
            try:
                with (mock.patch.object(offline_runtime.subprocess, 'run', fake_run),
                      mock.patch.object(offline_runtime.subprocess, 'check_output',
                                        lambda c, **k: good if 'vllm' in c[-1] else '3.12.13'),
                      mock.patch.object(offline_runtime.glob, 'glob', lambda pattern: []),
                      mock.patch.object(offline_runtime, 'extract_standalone', lambda *a: tmp / 'cpython/bin/python3.12'),
                      mock.patch.object(offline_runtime, 'image_site_dirs',
                                        lambda *a: ['/usr/local/lib/python3.12/dist-packages']),
                      mock.patch.object(offline_runtime, 'build_harness_farm', farm),
                      mock.patch.object(offline_runtime.shutil, 'which', lambda n: str(tmp / 'bin' / n))):
                    py = offline_runtime.setup(wheelhouse, DATASET, tmp / 'working', content=content,
                                               python=str(fake_python), log=lambda *_: None, staging=tmp / 'staging')
            finally:
                offline_runtime.os.environ.clear()
                offline_runtime.os.environ.update(env_before)
            self.assertEqual(py, str(content / 'py312/bin/python'))
            self.assertTrue((content / 'py312/bin/py-spy').is_symlink())
            installs = [c for c in calls if c[1:4] == ['-m', 'pip', 'install']]
            self.assertEqual(len(installs), 2)
            self.assertTrue(all('--no-index' in c for c in installs))
            self.assertEqual(farm.call_args[0][0], site)
            self.assertIn('pytest-timeout==2.4.0', [c for c in calls if c[1:3] == ['pip', 'install']][0])
            self.assertTrue(json.loads((tmp / 'working/runtime-identity.json').read_text())['farm']['linked'])


if __name__ == '__main__':
    unittest.main()
