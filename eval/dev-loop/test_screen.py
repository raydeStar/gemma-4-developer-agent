"""Synthetic CPU checks for prepare_screen.py and screen_report.py. No GPU, no inference, no network.

Run: python -m pytest eval/dev-loop/test_screen.py -q   (or python eval/dev-loop/test_screen.py)
"""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import prepare_screen
import screen_report


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class LatencyModelTests(unittest.TestCase):
    def test_correction_is_one_at_calibration_and_grows_with_arms(self):
        self.assertAlmostEqual(prepare_screen.latency_correction(2), 1.0)
        c3, c4 = prepare_screen.latency_correction(3), prepare_screen.latency_correction(4)
        self.assertTrue(1.0 < c3 < c4 < 1.45, (c3, c4))

    def test_default_scales(self):
        s2 = prepare_screen.default_time_scales(2)
        self.assertEqual(s2['40GB'], 0.61)
        self.assertLess(s2['80GB'], s2['40GB'])
        self.assertGreater(prepare_screen.default_time_scales(3)['40GB'], 0.61)


class LaunchPatchTests(unittest.TestCase):
    def run_patch(self, config, gpu):
        ns = {'config': config, 'gpu': gpu}
        exec(compile('if True:\n' + prepare_screen.LAUNCH_PATCH, 'patch', 'exec'), ns)
        return ns['config']

    def test_picks_scale_by_gpu(self):
        by = {'40GB': 0.7, '80GB': 0.63}
        cfg = self.run_patch({'time_scale': 0.7, 'time_scale_by_gpu': dict(by)}, 'NVIDIA A100-SXM4-80GB, 81920 MiB')
        self.assertEqual((cfg['time_scale'], cfg['time_scale_gpu']), (0.63, '80GB'))
        self.assertNotIn('time_scale_by_gpu', cfg)

    def test_unknown_gpu_refuses(self):
        with self.assertRaises(AssertionError):
            self.run_patch({'time_scale_by_gpu': {'40GB': 0.7, '80GB': 0.63}}, 'NVIDIA L4, 23034 MiB')

    def test_no_table_leaves_config(self):
        self.assertEqual(self.run_patch({'time_scale': 0.5}, 'x')['time_scale'], 0.5)


class StageTests(unittest.TestCase):
    """Stages against the real common dataset and real bundles into a temp dir (nothing published)."""

    def stage(self, **kw):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        args = dict(baseline='ext-budgetaware-v2', candidates=['v2-fast6'], out=str(Path(tmp.name) / 's'),
                    parser_check=False)
        args.update(kw)
        return prepare_screen.stage(**args), Path(tmp.name) / 's'

    def test_three_arm_swing_screen(self):
        info, target = self.stage(candidates=['v2-fast6', 'v2-think2048'])
        data = target / 'dataset'
        queue = json.loads((data / 'queue.json').read_text())
        config = queue['configs']['full54']
        bench = json.loads((data / 'bench_config.json').read_text())
        table = json.loads(prepare_screen.TASKS_FILE.read_text())
        self.assertEqual(config, bench)
        self.assertEqual(queue['phases'], ['full54'])
        self.assertEqual(set(config['tasks']), set(table['swing20']))
        self.assertNotIn('marshmallow_1524', config['tasks'])
        self.assertEqual(config['bundles'], ['ext-budgetaware-v2', 'v2-fast6', 'v2-think2048'])
        self.assertEqual((config['concurrency'], config['task_parallel']), (3, 1))
        self.assertEqual(config['time_scale_by_gpu'], prepare_screen.default_time_scales(3))
        self.assertEqual(config['time_scale'], config['time_scale_by_gpu']['40GB'])
        self.assertEqual((queue['execution_cap_minutes'], queue['hard_cap_minutes']), (520, 530))
        # every arm's flattened files present
        for arm in config['bundles']:
            self.assertTrue(list(data.glob(arm + '__eval_config.yaml')), arm)
        # members cover every file and match
        members = json.loads((data / 'members.json').read_text())
        files = {p.name for p in data.iterdir() if p.is_file()} - {'members.json', 'dataset-metadata.json'}
        self.assertEqual(set(members), files)
        for name, digest in members.items():
            self.assertEqual(sha(data / name), digest, name)
        # launch: label + GPU patch, boot pins its hash
        launch = (data / 'launch.py').read_text()
        self.assertIn(f"LABEL='{info['label']}'", launch)
        self.assertIn(prepare_screen.LAUNCH_ANCHOR + prepare_screen.LAUNCH_PATCH, launch)
        self.assertIn(sha(data / 'launch.py'), (target / 'boot.py').read_text())
        self.assertEqual(json.loads((data / 'dataset-metadata.json').read_text())['id'], 'raydestar/gemma-day-20261014')

    def test_repeat_baseline_is_byte_identical(self):
        _, target = self.stage(repeat_baseline=True)
        data = target / 'dataset'
        orig = sorted(p.name.split('__', 1)[1] for p in data.glob('ext-budgetaware-v2__*'))
        rep = sorted(p.name.split('__', 1)[1] for p in data.glob('ext-budgetaware-v2-rep__*'))
        self.assertEqual(orig, rep)
        for suffix in orig:
            self.assertEqual(sha(data / f'ext-budgetaware-v2__{suffix}'), sha(data / f'ext-budgetaware-v2-rep__{suffix}'))
        self.assertEqual(json.loads((data / 'queue.json').read_text())['configs']['full54']['concurrency'], 3)

    def test_full54_override_scale_no_gpu_patch(self):
        info, target = self.stage(tasks='full54', time_scale=0.65)
        config = json.loads((target / 'dataset/queue.json').read_text())['configs']['full54']
        self.assertEqual((len(config['tasks']), config['time_scale']), (54, 0.65))
        self.assertNotIn('time_scale_by_gpu', config)
        self.assertNotIn('TIME_SCALE', (target / 'dataset/launch.py').read_text())
        self.assertFalse(info['gpu_adjust'])

    def test_canaries_and_refusals(self):
        _, target = self.stage(canaries=True)
        tasks = json.loads((target / 'dataset/queue.json').read_text())['configs']['full54']['tasks']
        self.assertEqual(len(tasks), 23)
        with self.assertRaises(SystemExit):
            self.stage(tasks='marshmallow_1524,pvlib_1154')
        with self.assertRaises(SystemExit):
            self.stage(tasks='not_a_task')
        with self.assertRaises(SystemExit):
            self.stage(candidates=['v2-fast6', 'v2-think2048', 'v2-notes'], repeat_baseline=True)  # 5 arms
        with self.assertRaises(SystemExit):
            self.stage(candidates=['ext-budgetaware-v2'])  # duplicate arm


def row(task, bundle, resolved, **kw):
    r = {'task': task, 'bundle': bundle, 'resolved': resolved, 'wall_seconds': 120.0, 'total_llm_calls': 20,
         'error_message': None, 'test_exit_code': 0 if resolved else 1}
    r.update(kw)
    return r


class ReportTests(unittest.TestCase):
    def test_sign_test_exact(self):
        self.assertEqual(screen_report.sign_test(0, 0), 1.0)
        self.assertAlmostEqual(screen_report.sign_test(5, 0), 0.0625)
        self.assertAlmostEqual(screen_report.sign_test(0, 6), 0.03125)
        self.assertAlmostEqual(screen_report.sign_test(7, 1), 0.0703125)
        self.assertEqual(screen_report.sign_test(3, 3), 1.0)

    def test_report_pairs_and_flags(self):
        delta = {'vllm:e2e_request_latency_seconds_sum': 360.0, 'vllm:inter_token_latency_seconds_sum': 30.0,
                 'vllm:inter_token_latency_seconds_count': 1000, 'vllm:request_prefill_time_seconds_sum': 7.0,
                 'vllm:request_prefill_time_seconds_count': 10}
        runs = [row('t1', 'base', True), row('t1', 'cand', False), row('t1', 'cand2', True),
                row('t2', 'base', False), row('t2', 'cand', True), row('t2', 'cand2', True),
                row('t3', 'base', False), row('t3', 'cand', True, error_message='Agent exceeded session timeout'),
                row('t3', 'cand2', False, exception='Group process produced no result'),
                row('t4', 'base', False, test_exit_code=4), row('t4', 'cand', True), row('t4', 'cand2', False),
                row('marshmallow_1524', 'base', True), row('marshmallow_1524', 'cand', True),
                row('marshmallow_1524', 'cand2', True)]
        for r in runs:
            r['vllm_delta'] = delta
        summary = {'config': {'bundles': ['base', 'cand', 'cand2'], 'time_scale': 0.7,
                              'tasks': ['t1', 't2', 't3', 't4', 'marshmallow_1524']}, 'runs': runs}
        out = screen_report.report(summary, 'base')
        self.assertEqual(out['per_bundle']['base']['solved'], 2)
        self.assertEqual((out['per_bundle']['cand2']['attempted'], out['per_bundle']['cand2']['infra']), (4, 1))
        self.assertEqual(out['per_bundle']['cand']['timeouts'], 1)
        p = out['paired_vs_baseline']['cand']
        self.assertEqual((p['wins'], p['losses'], p['ties']), (3, 1, 1))
        self.assertEqual(p['win_tasks'], ['t2', 't3', 't4'])
        p2 = out['paired_vs_baseline']['cand2']
        self.assertEqual((p2['wins'], p2['losses'], p2['ties']), (1, 0, 3))  # t3 dropped (infra)
        kinds = {(f['task'], f['bundle']): f['flag'] for f in out['flags']}
        self.assertEqual(kinds[('t3', 'cand2')], 'INFRA')
        self.assertEqual(kinds[('t4', 'base')], 'SUSPECT')
        self.assertEqual(kinds[('marshmallow_1524', 'base')], 'FLAGGED-TASK')
        lat = out['latency']
        self.assertEqual(lat['itl_ms'], 30.0)
        self.assertEqual(lat['mean_streams'], 3.0)
        self.assertGreater(lat['per_call_vs_ref'], 1.0)
        self.assertLess(lat['hosted_equivalent_time_scale'], 0.7)
        self.assertIn('cand vs base: 3W/1L', screen_report.render(out))

    def test_find_summary_ignores_groups(self):
        with tempfile.TemporaryDirectory() as tmp:
            top = Path(tmp) / 'working/full54'
            (top / 'groups/pvlib').mkdir(parents=True)
            (top / 'summary.json').write_text('{}')
            (top / 'groups/pvlib/summary.json').write_text('{}')
            self.assertEqual(screen_report.find_summary(tmp), top / 'summary.json')


# ---------------------------------------------------------------------------------------------------------------
# Evidence checkpoints, adapter staging and --fetch. A fake `kaggle` CLI on PATH stores each dataset version under a
# temp dir; nothing touches the network.

FAKE_KAGGLE = r'''
import json, os, shutil, sys
from pathlib import Path
root = Path(os.environ['FAKE_KAGGLE_ROOT'])
args = sys.argv[1:]
with open(root / 'calls.jsonl', 'a') as log:
    log.write(json.dumps(args) + '\n')
opt = lambda name: args[args.index(name) + 1]
fail = os.environ.get('FAKE_KAGGLE_FAIL', '')
if args[:2] in (['datasets', 'create'], ['datasets', 'version']):
    folder = Path(opt('-p'))
    meta = json.loads((folder / 'dataset-metadata.json').read_text())
    ds = root / 'datasets' / meta['id']
    files = sorted(p.name for p in folder.iterdir())
    if fail == 'all' or (fail == 'full' and 'evidence.zip' in files):
        print('Dataset version creation error: simulated')   # the real CLI exits 0 on API errors
        sys.exit(0)
    if args[1] == 'create':
        if ds.exists():
            print('Dataset creation error: already exists')
            sys.exit(0)
        n = 1
    else:
        if not ds.exists():
            print('404 Client Error: Not Found')
            sys.exit(1)
        n = len(list(ds.iterdir())) + 1
    shutil.copytree(folder, ds / ('v%d' % n))
    print('Dataset version is being created. Please check progress at https://example.invalid')
elif args[:2] == ['datasets', 'download']:
    ds = root / 'datasets' / args[2]
    if not ds.exists():
        print('404 Client Error: Not Found')
        sys.exit(1)
    latest = max(ds.iterdir(), key=lambda p: int(p.name[1:]))
    shutil.copy2(latest / opt('-f'), Path(opt('-p')) / opt('-f'))
else:
    print('unsupported', args)
    sys.exit(2)
'''

CRASH_RUNNER = r'''
import os, sys, time, threading
from pathlib import Path
block, content, label = sys.argv[1:4]
class Runtime:
    def unassign(self):
        raise SystemExit('unassign called')
content = Path(content)
ns = {'LABEL': label, 'START': time.monotonic(), 'runtime': Runtime(), 'MARK': content / 'structural-attempt.json',
      'DEST': content / 'structural-evidence' / label, '__name__': 'launch'}
exec(compile(Path(block).read_text(), 'launch-evidence', 'exec'), ns)
ns.update(CONTENT=content, WORK=content / 'working', EVBOX=content / 'evidence-upload', UPLOAD_RETRY_SECONDS=0)
def crash(folder):
    os._exit(9)   # the runtime dies while zipping, after the snapshot went up
ns['build_full_zip'] = crash
ns['capture']()
'''


def evidence_block(launch_text):
    start = launch_text.index('# --- evidence (spliced into launch.py')
    end = launch_text.index('# --- end evidence ---')
    return launch_text[start:end]


class FakeKaggle:
    """Context: fake kaggle on PATH, registry dir, call log."""

    def __init__(self, tmp, fail=''):
        import os
        self.root = Path(tmp) / 'kaggle-registry'
        self.root.mkdir(parents=True, exist_ok=True)
        bindir = Path(tmp) / 'bin'
        bindir.mkdir(exist_ok=True)
        script = bindir / 'fake_kaggle.py'
        script.write_text(FAKE_KAGGLE)
        if os.name == 'nt':
            (bindir / 'kaggle.cmd').write_text(f'@"{sys.executable}" "{script}" %*\r\n')
        else:
            shim = bindir / 'kaggle'
            shim.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{script}" "$@"\n')
            shim.chmod(0o755)
        self.env = {'PATH': str(bindir) + os.pathsep + os.environ['PATH'], 'FAKE_KAGGLE_ROOT': str(self.root),
                    'FAKE_KAGGLE_FAIL': fail}

    def __enter__(self):
        from unittest import mock
        import os
        self.patch = mock.patch.dict(os.environ, self.env)
        self.patch.start()
        return self

    def __exit__(self, *exc):
        self.patch.stop()

    def versions(self, slug):
        ds = self.root / 'datasets' / slug
        return sorted(ds.iterdir(), key=lambda p: int(p.name[1:])) if ds.exists() else []

    def calls(self):
        path = self.root / 'calls.jsonl'
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


def zip_names(path):
    import zipfile
    with zipfile.ZipFile(path) as z:
        return set(z.namelist())


def zip_json(path, name):
    import zipfile
    with zipfile.ZipFile(path) as z:
        return json.loads(z.read(name))


LABEL = 'screen2-full54-test-arm-vs-base'


def make_run_tree(content, top_summary=True):
    """A finished-looking /content: summaries, groups, traces, adapter copies, a large file, a long log."""
    work = content / 'working/full54'
    rows = [row('t1', 'base', True), row('t1', 'cand', False), row('t2', 'base', False), row('t2', 'cand', True)]
    config = {'bundles': ['base', 'cand'], 'tasks': ['t1', 't2', 't3'], 'time_scale': 0.61}
    (work / 'groups/g1/agents/cand/adapters/rft').mkdir(parents=True)
    (work / 'groups/g2').mkdir(parents=True)
    (work / 'agents/cand/adapters/rft').mkdir(parents=True)
    (work / 'results/cand').mkdir(parents=True)
    if top_summary:
        (work / 'summary.json').write_text(json.dumps({'config': config, 'runs': rows[:2]}))
    (work / 'groups/g1/summary.json').write_text(json.dumps({'config': {**config, 'tasks': ['t1']}, 'runs': rows[:2]}))
    (work / 'groups/g2/summary.json').write_text(json.dumps({'config': {**config, 'tasks': ['t2']}, 'runs': rows[2:]}))
    (work / 'groups/g1/agents/cand/adapters/rft/adapter_model.safetensors').write_bytes(b'w' * 300)
    (work / 'groups/g1/agents/cand/adapters/rft/adapter_config.json').write_text('{"r": 32}')
    (work / 'agents/cand/adapters/rft/adapter_config.json').write_text('{"r": 32}')
    (work / 'agents/cand/agent.yaml').write_text('adapter: rft\n')
    (work / 'results/cand/trace.jsonl').write_text('{"turn": 1}\n')
    (work / 'big.bin').write_bytes(b'x' * 6000)
    (content / 'structural-full54.log').write_bytes(b'early line\n' + b'y' * 5000 + b'\nlast line\n')
    (content / 'structural-attempt.json').write_text(json.dumps({'label': LABEL}))
    (content / 'full54-config.json').write_text(json.dumps(config))
    (content / 'structural-evidence' / LABEL).mkdir(parents=True)


class EvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        target = Path(cls.tmp.name) / 's'
        info = prepare_screen.stage('ext-budgetaware-v2', ['v2-fast6'], str(target), label=LABEL, parser_check=False)
        cls.slug = info['evidence_dataset']
        cls.launch = (target / 'dataset/launch.py').read_text()
        cls.block = evidence_block(cls.launch)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.content = self.base / 'content'
        self.content.mkdir()

    def load(self):
        import time
        unassigned = []
        ns = {'LABEL': LABEL, 'START': time.monotonic(), 'MARK': self.content / 'structural-attempt.json',
              'DEST': self.content / 'structural-evidence' / LABEL,
              'runtime': type('R', (), {'unassign': lambda self: unassigned.append(1)})()}
        exec(compile(self.block, 'launch-evidence', 'exec'), ns)
        ns.update(CONTENT=self.content, WORK=self.content / 'working', EVBOX=self.content / 'evidence-upload',
                  UPLOAD_RETRY_SECONDS=0, MAX_EVIDENCE_BYTES=5000, LOG_TAIL_BYTES=1000)
        return ns

    def test_staged_launch_wires_evidence(self):
        self.assertRegex(self.slug, r'^raydestar/gemma-bench-[0-9a-f]{10}$')
        self.assertEqual(self.slug, screen_report.evidence_slug(LABEL))
        self.assertIn(f"EVIDENCE_DATASET='{self.slug}'", self.launch)
        self.assertNotIn("'raydestar/gemma-colab-bench'", self.launch)
        self.assertEqual(self.launch.count('def capture():'), 1)
        self.assertEqual(self.launch.count('def release_cap():'), 1)
        self.assertIn('threading.Thread(target=checkpoint_loop,daemon=True).start()', self.launch)
        self.assertIn("        FINAL.clear()\n        print('PHASE_START',", self.launch)
        self.assertIn('WITH_ADAPTERS=False', self.launch)
        self.assertIn('530*60', self.launch)
        compile(self.launch, 'launch.py', 'exec')

    def test_skip_rules(self):
        ns = self.load()
        skip = ns['evidence_skip']
        self.assertEqual(skip('working/full54/agents/b/adapters/rft/adapter_config.json', 10), 'bundle adapter dir')
        self.assertEqual(skip('working/full54/groups/g/agents/b/adapters/x/README', 10), 'bundle adapter dir')
        self.assertEqual(skip('anything/model.safetensors', 10), 'adapter weights')
        self.assertEqual(skip('working/full54/summary.json', 5001), 'over size cap')
        self.assertIsNone(skip('working/full54/agents/b/agent.yaml', 10))
        self.assertIsNone(skip('working/full54/adapters/notes.txt', 10))

    def test_checkpoint_then_capture(self):
        make_run_tree(self.content)
        ns = self.load()
        with FakeKaggle(self.base) as fk:
            self.assertTrue(ns['checkpoint_once']('periodic'))
            v1 = fk.versions(self.slug)
            self.assertEqual(len(v1), 1)
            names = zip_names(v1[0] / 'snapshot.zip')
            self.assertEqual(names, {'run-status.json', 'structural-attempt.json', 'structural-full54.log',
                                     'full54-config.json', 'working/full54/summary.json',
                                     'working/full54/groups/g1/summary.json', 'working/full54/groups/g2/summary.json',
                                     'snapshot-info.json'})
            meta = json.loads((v1[0] / 'dataset-metadata.json').read_text())
            self.assertEqual((meta['id'], meta['isPrivate']), (self.slug, True))
            info = zip_json(v1[0] / 'snapshot.zip', 'snapshot-info.json')
            self.assertEqual((info['final'], info['per_bundle']['cand']['returned']), (False, 2))
            import zipfile
            with zipfile.ZipFile(v1[0] / 'snapshot.zip') as z:
                log = z.read('structural-full54.log')
            self.assertTrue(log.startswith(b'[snapshot: last 1000') and log.endswith(b'last line\n'))

            ns['capture']()
            versions = fk.versions(self.slug)
            self.assertEqual(len(versions), 3)  # periodic, final snapshot, full
            self.assertEqual(sorted(p.name for p in versions[1].iterdir()), ['dataset-metadata.json', 'snapshot.zip'])
            self.assertTrue(zip_json(versions[1] / 'snapshot.zip', 'snapshot-info.json')['final'])
            full = versions[2]
            self.assertEqual(sorted(p.name for p in full.iterdir()),
                             ['dataset-metadata.json', 'evidence.zip', 'snapshot.zip'])
            names = zip_names(full / 'evidence.zip')
            self.assertIn('working/full54/results/cand/trace.jsonl', names)
            self.assertIn('working/full54/agents/cand/agent.yaml', names)
            self.assertIn('structural-full54.log.tail', names)  # over the (test) size cap: tail kept
            self.assertFalse([n for n in names if 'safetensors' in n or '/adapters/' in n or n.endswith('big.bin')])
            manifest = {m['path']: m for m in zip_json(full / 'evidence.zip', 'excluded-manifest.json')}
            weights = 'working/full54/groups/g1/agents/cand/adapters/rft/adapter_model.safetensors'
            self.assertEqual(manifest[weights]['sha256'], hashlib.sha256(b'w' * 300).hexdigest())
            self.assertEqual(manifest['working/full54/big.bin']['reason'], 'over size cap')
            self.assertEqual(manifest['working/full54/agents/cand/adapters/rft/adapter_config.json']['reason'],
                             'bundle adapter dir')
            self.assertEqual([c[1] for c in fk.calls()], ['create', 'version', 'version'])
            # after a good full upload, a late snapshot must not replace "latest"
            self.assertFalse(ns['checkpoint_once']('cap'))
            self.assertEqual(len(fk.versions(self.slug)), 3)

    def test_upload_failures_never_raise_from_checkpoints(self):
        ns = self.load()  # no working tree at all yet (model still downloading)
        with FakeKaggle(self.base, fail='all') as fk:
            self.assertFalse(ns['checkpoint_once']('periodic'))
            self.assertEqual(fk.versions(self.slug), [])
        import os
        from unittest import mock
        with mock.patch.dict(os.environ, {'PATH': str(self.base / 'empty')}):
            self.assertFalse(ns['checkpoint_once']('periodic'))  # kaggle missing: logged, not raised
        ns['UPLOAD_LOCK'].acquire()
        try:
            self.assertFalse(ns['checkpoint_once']('periodic', 0.01))  # busy lock: skipped
        finally:
            ns['UPLOAD_LOCK'].release()

    def test_full_upload_failure_keeps_snapshot(self):
        make_run_tree(self.content)
        ns = self.load()
        with FakeKaggle(self.base, fail='full') as fk:
            with self.assertRaises(RuntimeError) as err:
                ns['capture']()
            self.assertIn('snapshot uploaded', str(err.exception))
            versions = fk.versions(self.slug)
            self.assertEqual(len(versions), 1)
            self.assertTrue(zip_json(versions[0] / 'snapshot.zip', 'snapshot-info.json')['final'])
            self.assertTrue((self.content / 'evidence-upload/full/evidence.zip').is_file())

    def test_crash_between_snapshot_and_full_then_fetch(self):
        import subprocess
        make_run_tree(self.content)
        block = self.base / 'block.py'
        block.write_text(self.block)
        runner = self.base / 'runner.py'
        runner.write_text(CRASH_RUNNER)
        with FakeKaggle(self.base) as fk:
            r = subprocess.run([sys.executable, str(runner), str(block), str(self.content), LABEL],
                               capture_output=True, text=True, timeout=120)
            self.assertEqual(r.returncode, 9, r.stdout + r.stderr)
            self.assertIn('EVIDENCE_SNAPSHOT final ok', r.stdout)
            self.assertNotIn('EVIDENCE_UPLOAD', r.stdout)
            versions = fk.versions(self.slug)
            self.assertEqual(len(versions), 1)
            self.assertFalse((versions[0] / 'evidence.zip').exists())
            # the owner reads the surviving snapshot by label
            out = screen_report.fetch(LABEL, self.base / 'fetched')
            summary, _ = screen_report.load_evidence(out)
            rep = screen_report.report(summary)
            self.assertEqual((rep['rows'], rep['expected_rows']), (4, 6))
            self.assertEqual(rep['paired_vs_baseline']['cand']['wins'], 1)
            self.assertIn('PARTIAL: 4/6', screen_report.render(rep))
            self.assertEqual(fk.calls()[-1][:3], ['datasets', 'download', self.slug])

    def test_fetch_mid_first_group(self):
        make_run_tree(self.content, top_summary=False)
        ns = self.load()
        with FakeKaggle(self.base) as fk:
            self.assertTrue(ns['checkpoint_once']('periodic'))
            out = screen_report.fetch(self.slug.split('/')[1], self.base / 'f2')
            summary, _ = screen_report.load_evidence(out)
            self.assertEqual(summary['config']['tasks'], ['t1', 't2', 't3'])  # from full54-config.json
            self.assertEqual(summary['partial_rows_from_groups'], 4)
            with self.assertRaises(SystemExit):
                screen_report.fetch('raydestar/gemma-bench-0000000000', self.base / 'f3')

    def test_release_cap_snapshots_then_unassigns(self):
        import time
        make_run_tree(self.content)
        ns = self.load()
        ns['START'] = time.monotonic() - (530 * 60 - 8)  # 8 s before the cap: snapshot, then release
        unassigned = []
        ns['runtime'] = type('R', (), {'unassign': lambda self: unassigned.append(1)})()
        with FakeKaggle(self.base) as fk:
            ns['release_cap']()
            self.assertEqual(unassigned, [1])
            self.assertEqual(len(fk.versions(self.slug)), 1)
            self.assertEqual(zip_json(fk.versions(self.slug)[0] / 'snapshot.zip', 'snapshot-info.json')['tag'], 'cap')

    def test_resolve_slug(self):
        self.assertEqual(screen_report.resolve_slug(LABEL), self.slug)
        self.assertEqual(screen_report.resolve_slug(self.slug.split('/')[1]), self.slug)
        self.assertEqual(screen_report.resolve_slug('me/x'), 'me/x')


class AdapterStageTests(unittest.TestCase):
    ADS = 'raydestar/gemma-lora-rft-adapters-20261017'

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.local = self.base / 'adapters'
        self.local.mkdir()
        (self.local / 'rft_r32_e2__adapter_config.json').write_text('{"r": 32}')
        (self.local / 'rft_r32_e2__adapter_model.safetensors').write_bytes(b'weights')
        self.n = 0

    def stage(self, **kw):
        self.n += 1
        args = dict(baseline='v5l-bflimits', candidates=['v5l-rft'], out=str(self.base / f's{self.n}'),
                    tasks='full54', parser_check=False, adapters=['v5l-rft=rft=rft_r32_e2'],
                    adapter_dataset=self.ADS, adapter_local=str(self.local))
        args.update(kw)
        return prepare_screen.stage(**args), Path(args['out'])

    def test_adapter_stage(self):
        info, target = self.stage()
        data = target / 'dataset'
        config = json.loads((data / 'queue.json').read_text())['configs']['full54']
        self.assertEqual(config, json.loads((data / 'bench_config.json').read_text()))
        self.assertEqual(config['adapter_sources'], {'v5l-rft': {'rft': 'rft_r32_e2'}})
        self.assertEqual(config['adapter_sha256']['v5l-rft']['rft'],
                         {'adapter_config.json': hashlib.sha256(b'{"r": 32}').hexdigest(),
                          'adapter_model.safetensors': hashlib.sha256(b'weights').hexdigest()})
        launch = (data / 'launch.py').read_text()
        self.assertIn('WITH_ADAPTERS=True\n', launch)
        self.assertIn(f"EVIDENCE_DATASET='{info['evidence_dataset']}'", launch)
        download = (data / 'setup_download.py').read_text()
        self.assertIn(f"'datasets', 'download', '{self.ADS}'], K / 'datasets/{self.ADS}'", download)
        self.assertNotIn('gemma-lora-adapters', download)
        main = (data / 'bench_main_gemma.py').read_text()
        self.assertIn(prepare_screen.ADAPTER_GLOB_FIX, main)
        self.assertNotIn(prepare_screen.ADAPTER_GLOB, main)
        self.assertFalse(list(data.glob('*adapters-SLASH-*')))
        members = json.loads((data / 'members.json').read_text())
        for name, digest in members.items():
            self.assertEqual(sha(data / name), digest, name)
        self.assertIn(sha(data / 'launch.py'), (target / 'boot.py').read_text())
        # the reference run's hand-made bench_main fix is reproduced byte for byte
        ref = prepare_screen.ROOT / 'eval/dev-loop/20261017/full54-v5lrft-vs-v5l-hostedcap/dataset/bench_main_gemma.py'
        if ref.exists():
            self.assertEqual(sha(ref), sha(data / 'bench_main_gemma.py'))

    def test_sha_file_pins_and_mismatch(self):
        good = self.base / 'good.sha256'
        cfg, model = hashlib.sha256(b'{"r": 32}').hexdigest(), hashlib.sha256(b'weights').hexdigest()
        good.write_text(f'{cfg}  rft_r32_e2__adapter_config.json\n{model} *x/rft_r32_e2__adapter_model.safetensors\n')
        info, _ = self.stage(adapter_local=None, adapter_sha=str(good))
        self.assertEqual(info['adapters'], {'v5l-rft': {'rft': 'rft_r32_e2'}})
        bad = self.base / 'bad.json'
        bad.write_text(json.dumps({'rft_r32_e2__adapter_model.safetensors': '0' * 64}))
        with self.assertRaises(SystemExit):
            self.stage(adapter_sha=str(bad))  # disagrees with the local bytes
        with self.assertRaises(SystemExit):
            self.stage(adapter_local=None, adapter_sha=str(bad))  # config hash missing

    def test_refusals(self):
        refusals = [dict(adapters=[]),  # v5l-rft declares an adapter nobody supplies
                    dict(adapters=['v5l-rft=other=rft_r32_e2']),  # name differs from agent.yaml
                    dict(adapters=['v5l-bflimits=rft=rft_r32_e2', 'v5l-rft=rft=rft_r32_e2']),  # no adapter line
                    dict(adapters=['nope=rft=rft_r32_e2', 'v5l-rft=rft=rft_r32_e2']),  # not an arm
                    dict(adapters=['v5l-rft=rft']),  # malformed
                    dict(adapter_local=None),  # nothing pins the bytes
                    dict(adapter_dataset=None),
                    dict(adapters=['v5l-rft=rft=missing_prefix'])]  # no local files
        for kw in refusals:
            with self.subTest(kw=kw), self.assertRaises(SystemExit):
                self.stage(**kw)

    def test_stray_adapter_files_refused(self):
        import shutil
        root = self.base / 'root'
        for name in ('v5l-rft', 'v5l-bflimits'):
            shutil.copytree(prepare_screen.ROOT / 'submissions' / name, root / 'submissions' / name)
        (root / 'submissions/v5l-rft/adapters/rft').mkdir(parents=True)
        (root / 'submissions/v5l-rft/adapters/rft/PLACEHOLDER.md').write_text('x')
        with self.assertRaises(SystemExit):
            self.stage(root=root)
        (root / 'submissions/v5l-rft/adapters/rft/PLACEHOLDER.md').unlink()
        info, _ = self.stage(root=root)  # an empty adapters/ dir is fine
        self.assertEqual(info['arms'], ['v5l-bflimits', 'v5l-rft'])

    def test_cli_refuses_a_reused_label(self):
        staged = prepare_screen.staged_labels()
        if 'screen2-full54-v5l-rft-vs-v5l-bflimits' not in staged:
            self.skipTest('reference run not present')
        with self.assertRaises(SystemExit) as err:
            prepare_screen.main(['--baseline', 'v5l-bflimits', '--candidates', 'v5l-rft', '--tasks', 'full54',
                                 '--out', str(self.base / 'cli')])
        self.assertIn('already staged', str(err.exception))
        self.assertFalse((self.base / 'cli').exists())


if __name__ == '__main__':
    unittest.main()
