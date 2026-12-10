"""CPU checks for the harness-only runtime (Kaggle v4 lesson: the image's ~970 packages and pytest11 plugins leaked
into task envs and test sandboxes) and the pre-vLLM smoke.

The Linux tests build real envs offline from the staged wheels and the shipped standalone CPython; run under WSL:
    unshare -rn python3.12 -B -m unittest test_harness_runtime        (uv on PATH)
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DATASET = HERE / 'dataset'
RFT_CODE = ROOT / 'eval/lora-rft-20261016/dataset-v2'
sys.path.insert(0, str(HERE))
import offline_runtime
import stage_offline_wheels

KERNELS = {
    'heldout': ROOT / 'eval/kaggle-heldout-bench/kernel/gemma_heldout_bench_l4.py',
    'rft': ROOT / 'eval/lora-rft-20261016/kaggle-kernel/gemma_lora_rft_gen_l4.py',
}
LINUX_UV = sys.platform == 'linux' and shutil.which('uv') is not None


class StaticTests(unittest.TestCase):
    def test_closure_is_colab_py312(self):
        closure = json.loads((DATASET / 'harness-closure.json').read_text())
        self.assertEqual(closure, stage_offline_wheels.colab_closure())
        names = set(closure['names'])
        for name in offline_runtime.EXPECTED_PACKAGES:
            self.assertIn(offline_runtime.normalize(name), names)
        self.assertTrue({'pytest', 'pytest-timeout', 'anyio'} <= names)
        self.assertFalse({'langsmith', 'pip'} & names)  # v4's breaking plugin was never in Colab's base
        self.assertEqual(closure['colab_versions']['pytest-timeout'], offline_runtime.FARM_EXTRAS[0].split('==')[1])

    def test_kernels_link_bench_code_unchanged_and_smoke_before_vllm(self):
        for name, path in KERNELS.items():
            text = path.read_text()
            self.assertNotIn('patch_bench_code', text, name)
            self.assertIn({'heldout': "K / 'datasets' / BENCH_DATASET: bench_src",
                           'rft': "K / 'datasets' / LAUNCH_DATASET: launch_src"}[name], text)
            smoke, launch = text.index('offline_runtime.prepare_and_smoke('), text.index("'run_structural_bench.py'), ")
            self.assertLess(text.index('offline_runtime.setup('), smoke, name)
            self.assertLess(smoke, launch, name)  # run_bench.py starts vLLM; the smoke runs first
            self.assertIn("'ENV_SMOKE_FAILED' if 'env_smoke_error' in record else 'ERROR'", text, name)
            self.assertIn("CONTENT / 'cpython'", text, name)

    def test_judge(self):
        good = {'returncode': 0, 'stderr_tail': '', 'versions': {'a': '1'},
                'collect': {'returncode': 0, 'tail': 'test_x.py::test_ok\n\n1 test collected in 0.01s'},
                'sandbox': {'sys_path': ['/content/py312/lib/python3.12/site-packages'],
                            'pytest11': [['anyio', 'anyio', '/content/py312/lib/python3.12/site-packages']]}}
        forbidden = ['/usr/local/lib/python3', '/usr/lib/python3']
        self.assertEqual(offline_runtime.judge(good, {'a': '1'}, forbidden), [])
        bad = json.loads(json.dumps(good))
        bad['collect'] = {'returncode': 1, 'tail': 'ImportError while loading conftest'}
        bad['sandbox']['sys_path'].append('/usr/local/lib/python3.12/dist-packages')
        bad['sandbox']['pytest11'].append(['langsmith_plugin', 'langsmith', '/usr/local/lib/python3.12/dist-packages'])
        bad['stderr_tail'] = 'Error in sitecustomize; ...'
        problems = offline_runtime.judge(bad, {'a': '2'}, forbidden)
        self.assertEqual(len(problems), 5, problems)
        self.assertTrue(any('langsmith' in p for p in problems))

    def test_manifest_lists_standalone_and_closure(self):
        manifest = json.loads((DATASET / 'wheels-manifest.json').read_text())
        archive = DATASET / offline_runtime.STANDALONE
        self.assertEqual(manifest['standalone']['name'], offline_runtime.STANDALONE)
        self.assertEqual(manifest['standalone']['sha256'], offline_runtime.sha256(archive))
        self.assertEqual(manifest['standalone']['version'], '3.12.13')  # the Kaggle image's Python
        self.assertEqual(manifest['harness_closure_sha256'], offline_runtime.sha256(DATASET / 'harness-closure.json'))
        self.assertTrue(archive.name.endswith('.bin'))  # Kaggle auto-extracts .tar.gz uploads


def write_dist(site, name, version, files, entry_points=None):
    """A minimal installed distribution with RECORD (as pip/uv write)."""
    info = site / f'{name}-{version}.dist-info'
    info.mkdir(parents=True)
    (info / 'METADATA').write_text(f'Metadata-Version: 2.1\nName: {name}\nVersion: {version}\n')
    if entry_points:
        (info / 'entry_points.txt').write_text(entry_points)
    for rel, text in files.items():
        path = site / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    record = list(files) + [f'{info.name}/METADATA', f'{info.name}/RECORD'] + \
        ([f'{info.name}/entry_points.txt'] if entry_points else [])
    (info / 'RECORD').write_text(''.join(f'{r},,\n' for r in record))


@unittest.skipUnless(LINUX_UV, 'needs Linux with uv (run under WSL)')
class PollutedImageTests(unittest.TestCase):
    """A fake image site dir like Kaggle's: harness packages next to a foreign pytest11 plugin that breaks import
    and a google/ namespace shared by a harness and a foreign distribution."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp())
        cls.env = {**os.environ, **offline_runtime.offline_environment(DATASET), 'UV_CACHE_DIR': str(cls.tmp / 'uvc')}
        cls.image = cls.tmp / 'image/lib/python3.12/site-packages'
        cls.image.mkdir(parents=True)
        subprocess.run(['uv', 'pip', 'install', '-q', '--target', str(cls.image), '--no-deps', 'pytest==8.3.5',
                        'pluggy==1.6.0', 'iniconfig==2.3.1', 'packaging==26.3', 'six==1.17.0'], check=True, env=cls.env)
        write_dist(cls.image, 'fakeengine', '1.0', {'fakeengine/__init__.py': 'VERSION = "1.0"\n'})
        write_dist(cls.image, 'evilplugin', '0.1', {'evil_plugin.py': 'raise ImportError("foreign pytest plugin")\n'},
                   '[pytest11]\nevil = evil_plugin\n')
        write_dist(cls.image, 'gharness', '1.0', {'google/harnessns/__init__.py': 'OK = 1\n'})
        write_dist(cls.image, 'gforeign', '1.0', {'google/foreignns/__init__.py': 'OK = 1\n'})
        manifest = json.loads((DATASET / 'wheels-manifest.json').read_text())
        cls.root = offline_runtime.extract_standalone(DATASET / offline_runtime.STANDALONE, cls.tmp / 'cpython',
                                                      manifest['standalone']['sha256'])
        cls.data = cls.tmp / 'data'
        (cls.data / 'env/fake').mkdir(parents=True)
        (cls.data / 'env/fake/requirements.lock').write_text('six==1.17.0\n')
        shutil.copy2(RFT_CODE / 'pool__workspace_sitecustomize.py', cls.data / 'workspace_sitecustomize.py')
        (cls.data / 'tasks.jsonl').write_text(''.join(json.dumps({'instance_id': f'fake_{i}', 'repo': 'o/fake',
                                                                  'base_commit': 'abc'}) + '\n' for i in (1, 2)))
        cls.code = cls.tmp / 'code'  # a copy: the probe's subprocess may write __pycache__ next to bench_heldout.py
        shutil.copytree(RFT_CODE, cls.code, ignore=shutil.ignore_patterns('__pycache__'))
        cls.config = cls.tmp / 'config.json'
        cls.config.write_text(json.dumps({'tasks': ['fake_1', 'fake_2']}))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def venv(self, name):
        path = self.tmp / name
        subprocess.run(['uv', 'venv', '-q', '--python', str(self.root), str(path)], check=True, env=self.env)
        return path, next(path.glob('lib/python3.12/site-packages'))

    def py(self, python, code):
        return subprocess.run([str(python), '-c', code], capture_output=True, text=True, env=self.env)

    def smoke(self, python, label):
        old = dict(os.environ)
        os.environ.update(self.env)
        try:
            return offline_runtime.prepare_and_smoke(
                python, self.code, self.data, self.config, self.tmp / label / 'runtime', self.tmp / f'{label}.json',
                expected={'fakeengine': '1.0'}, imports=('fakeengine', 'six', 'pytest'),
                forbidden=[str(self.tmp / 'image')], workers=2, log=lambda *_: None)
        finally:
            os.environ.clear()
            os.environ.update(old)

    def test_standalone_root_is_clean(self):
        out = self.py(self.root, 'import ensurepip,json,site,sys;print(json.dumps([sys.version,site.getsitepackages()]))')
        version, sites = json.loads(out.stdout)
        self.assertTrue(version.startswith('3.12.13'))
        self.assertEqual([p for p in os.listdir(sites[0]) if not p.startswith(('pip', 'README'))], [])

    def test_farm_links_only_the_harness(self):
        venv, site = self.venv('farm-only')
        names = ['fakeengine', 'pytest', 'pluggy', 'iniconfig', 'packaging', 'gharness']
        farm = offline_runtime.build_harness_farm(site, names + ['notinstalled'], [self.image], log=lambda *_: None)
        self.assertEqual(sorted(farm['linked']), sorted(names))
        self.assertEqual(farm['missing'], ['notinstalled'])
        python = venv / 'bin/python'
        self.assertEqual(self.py(python, 'import fakeengine, pytest, google.harnessns').returncode, 0)
        for foreign in ('evil_plugin', 'google.foreignns', 'six'):
            self.assertNotEqual(self.py(python, f'import {foreign}').returncode, 0, foreign)
        self.assertTrue((site / 'google').is_dir() and not (site / 'google').is_symlink())  # shared namespace split
        self.assertTrue((site / 'google/harnessns').is_symlink())
        eps = self.py(python, 'import importlib.metadata as m;print([e.name for e in m.entry_points(group="pytest11")])')
        self.assertNotIn('evil', eps.stdout)

    def test_smoke_passes_on_the_farm_and_catches_v4_style_pollution(self):
        venv, site = self.venv('farm')
        offline_runtime.build_harness_farm(site, ['fakeengine', 'pytest', 'pluggy', 'iniconfig', 'packaging'],
                                           [self.image], log=lambda *_: None)
        report = self.smoke(venv / 'bin/python', 'clean')
        self.assertEqual((report['routes'], report['interpreters'], report['failed']), (2, 1, []))
        self.assertNotIn('evil', report['pytest11_seen'])
        sample = report['sample'][0]
        self.assertTrue(sample['sandbox_pip'])  # standalone CPython ships ensurepip, as Colab's python3.12-venv did
        self.assertFalse([p for p in sample['sandbox']['sys_path'] if str(self.tmp / 'image') in p])
        # v4 analogue: the whole image site is on the base's path, so sandboxes see the foreign plugin.
        polluted, polluted_site = self.venv('polluted')
        (polluted_site / 'image.pth').write_text(str(self.image) + '\n')
        with self.assertRaisesRegex(RuntimeError, 'failed the smoke'):
            self.smoke(polluted / 'bin/python', 'polluted')
        failed = json.loads((self.tmp / 'polluted.json').read_text())['failed'][0]
        self.assertTrue(any('evil' in p or 'collection failed' in p for p in failed['problems']), failed['problems'])


if __name__ == '__main__':
    unittest.main()
